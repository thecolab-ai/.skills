#!/usr/bin/env python3
"""Offline Northport checks for dates, columns, completeness and request errors."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture

NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def check(source, expected, *args, now=NOW):
    kwargs = {"side_effect": source} if isinstance(source, Exception) else {"return_value": source}
    with patch.object(cli.nzfetch, "fetch_text", **kwargs) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = now
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        if source is None:
            fetch.assert_not_called()
        else:
            fetch.assert_called_once()
        return data


def checks():
    good = fixture()
    check(None, 2, "--vessel", " ")
    check(None, 2, "--section", "departed")
    check(None, 2, "--eta-date", "2026-02-29")
    check(good, 2, "--vessel", "missing")
    check(good, 2, "--eta-date", "2026-12-24")
    data = check(good, 0, "--vessel", "SAMPLE")
    assert data["meta"]["listed"] == data["meta"]["total"] == 2
    assert data["meta"]["latest_data"] == "2027-01-04" and data["meta"]["timezone"] is None
    assert "UTC" in data["meta"]["warnings"][0]
    row, = check(good, 0, "--eta-date", "2027-01-02", "--section", "expected")["results"]
    assert row["cargo"] is None and row["eta"] == "2027-01-02T06:30"
    old = check(good, 0, now=NOW.replace(day=29))
    assert "stale" in old["meta"]["warnings"][-1]
    check(good, 6, now=NOW.replace(year=2027))
    # Client pagination does not limit the number of embedded rows.
    start = good.rindex("<tbody>") + len("<tbody>")
    extra = good[start:good.rindex("</tbody>")]
    full = good[:start] + "".join(extra.replace("Sample Ship", f"Test {i}") for i in range(26)) + good[start:]
    assert check(full, 0, "--section", "expected")["meta"]["total"] == 27
    for bad in ("", good[:-15], good + good, good.replace("ETA", "Arrival"), good.replace("Ship Name", ""),
                good.replace("2027-01-02T06", "2027-01-02T07"), good.replace("Sample Ship", ""),
                good.replace("<td>C</td>", ""), good.replace("2026-12-24", "2026-12-21").replace("24/12", "21/12"),
                good.replace("Expected Shipping", "In Port"), good.replace("<tr>", "<tr><td></td>"),
                good.replace("<tbody>", "<tbody>" + extra), good + '<a rel="next">Next</a>'):
        check(bad, 6)
    check(cli.nzfetch.Blocked("403"), 4)
    check(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["dates", "tables", "filters", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
