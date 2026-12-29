#!/usr/bin/env python3
"""Offline checks with Queensland Long Paddock source extracts."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
CSV = (ROOT / "tests/fixtures/recent.txt").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 23, 10, 30, tzinfo=timezone.utc)


def invoke(code, *args, text=CSV, failure=None, now=NOW):
    out = io.StringIO()
    with patch.object(cli, "read_text", return_value=text, side_effect=failure), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.return_value = now
        assert cli.main(["--json", *args]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] in (cli.URL, cli.MONTHLY, cli.COMPARISON)
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


MONTHLY = (ROOT / "tests/fixtures/monthly.txt").read_text()
JAN = datetime(1992, 1, 10, tzinfo=timezone.utc)


def check_fixture():
    data = invoke(0)
    assert data["meta"]["latest_data"] == "2026-12-23"
    assert len(data["results"]) == 30 and data["meta"]["paging_complete"]
    assert data["results"][-1] == dict(date="2026-12-23", tahiti_hpa=1009.66, darwin_hpa=1007.40,
                                      daily_contributor=-7.58, soi_30_day=-8.76, soi_90_day=-11.71)
    data = invoke(0, "--year", "1991", now=JAN, text=MONTHLY)
    assert data["meta"]["months_not_listed"] == [1, 2, 3, 4, 5]
    assert data["results"][0] == dict(date="1991-06", monthly_soi=-6.95)
    assert data["results"][-1]["monthly_soi"] == -18.64


def series_checks():
    sample = "Year Month SOI\n1999 1 15.36\n1999 2 8.53"
    for base in ("1933-1992", "‘1933 – 1992’"):
        data = invoke(0, "--year", "1999", "--base", base, text=sample)
        assert data["meta"]["baseline"] == "1933-1992" and "1933–1992" in data["meta"]["notice"]
        assert data["meta"]["source_url"] == cli.COMPARISON
        assert data["results"][0] == {"date": "1999-01", "monthly_soi": 15.36}
        assert data["meta"]["months_not_listed"] == list(range(3, 13))
    invoke(2, "--base", "1933-1992")
    invoke(2, "--year", "1998", "--base", "1933-1992")
    invoke(6, "--year", "1999", "--base", "1933-1992", text=MONTHLY)
    data = invoke(0, text=CSV.replace("1007.40", "-999.00"))
    meta = data["meta"]
    assert meta["baseline"] == "1887-1989" and "Preliminary" in meta["notice"]
    assert meta["skipped_count"] == 1 and meta["skipped"] == ["2026-12-23"]
    assert meta["source_total"] == 30 and meta["returned"] == 29 and "2026-12-23" in meta["notice"]
    assert meta["latest_data"] == "2026-12-23" and data["results"][-1]["date"] == "2026-12-22"
    damaged = invoke(0, text=CSV.replace("22-Dec-2026", "missing"))
    assert damaged["meta"]["skipped"] == ["2026-12-22"] and len(damaged["results"]) == 29
    # An unreadable boundary does not have verified dates on both sides.
    invoke(6, text=CSV.replace("24-Nov-2026", "missing"))
    invoke(6, text=CSV.replace("23-Dec-2026", "01-Jan-0001"))
    stale = invoke(0, now=NOW.replace(day=26), text=CSV.replace("1007.40", "-999.00"))
    assert "stale" in stale["meta"]["notice"]
    damaged = invoke(0, "--year", "1991", now=JAN, text=MONTHLY.replace("1991 10", "bad"))
    assert damaged["meta"]["skipped"] == ["1991-10"] and len(damaged["results"]) == 6
    for value in ("NA", "", "2.00 3.00"):
        data = invoke(0, "--year", "1991", now=JAN, text=MONTHLY.replace("-6.95", value))
        meta = data["meta"]
        assert meta["skipped"] == ["1991-06"] and meta["skipped_count"] == 1
        assert meta["months_not_listed"] == [1, 2, 3, 4, 5] and meta["returned"] == 6
        assert data["results"][0]["date"] == "1991-07"
    invoke(6, "--year", "1992", now=JAN, text=MONTHLY.rstrip() + "\n1992 1 NA")
    invoke(6, "--year", "1991", now=JAN, text="Year Month SOI\n1991 6 NA")


def errors():
    invoke(2, "--year", "1990")
    invoke(2, "--year", "1992", now=JAN, text=MONTHLY)
    invoke(2, "--page", "2")
    assert "stale" in invoke(0, now=NOW.replace(day=27))["meta"]["notice"]
    invoke(6, now=NOW.replace(day=22))
    assert "stale" in invoke(0, "--year", "1991", text=MONTHLY)["meta"]["notice"]
    for broken in ("", CSV[:-10], CSV.replace("Darwin", "Sydney"), CSV + "next",
                   CSV.replace("22-Dec", "21-Dec")):
        invoke(6, text=broken)
    # int() accepts underscores, but the year is also used as text for filtering.
    invoke(6, "--year", "1991", now=JAN, text=MONTHLY.replace("1991", "1_991", 1))
    for broken in ("", MONTHLY.splitlines()[0], MONTHLY + "next", MONTHLY.replace("1991 10", "1991 11"),
                   MONTHLY.replace("SOI", "Phase")):
        invoke(6, "--year", "1991", now=JAN, text=broken)
    invoke(4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


def check_redirects():
    url = cli.MONTHLY
    body = MONTHLY
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (body.encode(), "text/plain", url + "/")
        assert cli.read_text(url) == body
        fetch.return_value = (body.encode(), "text/plain", url + "/maintenance")
        try:
            cli.read_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc).lower()
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(ROOT)
    check_fixture()
    series_checks()
    errors()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
