#!/usr/bin/env python3
"""Deterministic CLI and CSV contract checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, fixtures
from contract_test import audit_skill


def probe(code, *args, body=SAMPLE, failure=None):
    raw = body.encode()
    info = {"url": cli.CSV, "format": "CSV", "size": len(SAMPLE.encode())}
    with patch.object(cli.nzfetch, "fetch_json", return_value={"success": True, "result": info}), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure, return_value=(raw, "text/csv", cli.CSV)), \
            redirect_stdout(io.StringIO()) as out:
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data
    assert data["meta"]["source_url"] == cli.CSV and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    fixtures()
    month = ("--month", "2026-10")
    data = probe(0, *month, "--route", "sydney-Melbourne", "--airline", "qantas")
    assert data["meta"]["total"] == 1 and data["results"][0]["arrivals_delayed"] == 223
    assert probe(0, *month)["results"][0]["airline"] == "All Airlines"
    probe(2, *month, "--route", "Melbourne-Sydney")
    probe(2, *month, "--airline", "Unknown")
    probe(2, "--month", "2026-13")
    probe(2, "--month", "2025-01")
    probe(6, *month, body=SAMPLE[:-1])
    probe(6, *month, body=SAMPLE.replace("Route", "Other"))
    probe(6, *month, body=SAMPLE.replace("Oct-26", "Sep-26"))
    probe(6, *month, body=SAMPLE.replace("All Airlines", "All Carriers"))
    probe(5, failure=cli.nzfetch.FetchError("timeout"))
    probe(4, failure=cli.nzfetch.Blocked("blocked"))
    limited = probe(4, failure=cli.nzfetch.RateLimited("429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    for text, now in [(SAMPLE, date(2027, 4, 1)), ("", date(2026, 12, 1))]:
        try:
            cli.parse(text, None, now)
        except ValueError:
            pass
        else:
            raise AssertionError("stale or empty source accepted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
