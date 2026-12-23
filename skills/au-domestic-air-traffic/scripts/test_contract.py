#!/usr/bin/env python3
"""Deterministic CLI and CSV contract checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, NATIONAL, fixtures
from contract_test import audit_skill


def probe(code, *args, body=SAMPLE, failure=None):
    url = cli.BASE + cli.FILES[args[0]]
    raw = body.encode()
    info = {"url": url, "format": "CSV", "size": len((NATIONAL if args[0] == "national" else SAMPLE).encode())}
    with patch.object(cli.nzfetch, "fetch_json", return_value={"success": True, "result": info}), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure, return_value=(raw, "text/csv", url)), \
            redirect_stdout(io.StringIO()) as out:
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data
    assert data["meta"]["source_url"].startswith("https://data.gov.au/") and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    fixtures()
    month = ("routes", "--month", "2026-07")
    data = probe(0, *month, "--city", "Sydney", "--other-city", "melbourne")
    assert data["meta"]["total"] == 1 and data["results"][0]["passenger_load_factor_pct"] == 84.5
    assert data["meta"]["paging_complete"]
    precise = SAMPLE.replace("84.5", "70.26806872")
    with patch.object(cli.nzfetch, "fetch_json", return_value={"success": True, "result": {"url": cli.BASE + cli.FILES["routes"], "format": "CSV", "size": len(precise.encode())}}), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(precise.encode(), "text/csv", cli.BASE + cli.FILES["routes"])), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([*month, "--city", "Sydney", "--other-city", "melbourne", "--json"]) == 0
    assert json.loads(out.getvalue())["results"][0]["passenger_load_factor_pct"] == 70.26806872
    assert probe(0, "national", *month[1:], body=NATIONAL)["results"][0]["passenger_trips"] == 5331404
    probe(2, "national", *month[1:], "--city", "Sydney")
    probe(2, *month, "--city", "unknown")
    probe(2, *month, "--other-city", "Melbourne")
    probe(2, "routes", "--month", "2026-13")
    probe(2, "routes", "--month", "2025-01")
    probe(6, *month, body=SAMPLE[:-1])
    for old, new in (("Passenger_Trips", "Passenger_Count"), ("Jul-26", "Jan-26"), ("384454", "      ")):
        probe(6, *month, body=SAMPLE.replace(old, new))
    for text, now in [(SAMPLE, date(2026, 5, 1)), ("", date(2026, 12, 1)),
                      (SAMPLE + SAMPLE.splitlines()[-1].replace("665376", "665377"), date(2026, 12, 1))]:
        try:
            cli.parse(text, "routes", "2026-07", now)
        except ValueError:
            pass
        else:
            raise AssertionError("Future, empty or conflicting data accepted")
    probe(5, *month, failure=cli.nzfetch.FetchError("timeout"))
    probe(4, *month, failure=cli.nzfetch.Blocked("blocked"))
    limited = probe(4, *month, failure=cli.nzfetch.RateLimited("429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
