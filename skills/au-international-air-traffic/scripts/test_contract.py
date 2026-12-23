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
    month = ("--month", "2026-06")
    data = probe(0, *month, "--country", "new zealand", "--foreign-port", "Auckland")
    assert data["meta"]["total"] == 2 and data["results"][0]["passengers_total"] == 61113
    assert data["meta"]["paging_complete"]
    old = probe(0, "--month", "1985-01", "--australian-port", "Adelaide")
    assert any("partial" in w for w in old["meta"]["warnings"])
    for option in ("--country", "--foreign-port", "--australian-port"):
        probe(2, *month, option, "unknown")
    probe(2, "--month", "2026-13")
    probe(2, "--month", "2025-01")
    probe(6, *month, body=SAMPLE[:-1])
    for old, new in (("Passengers_In", "Passengers_XX"), ("46174", "46175"),
                     ("84493", "84494"), ("41746", "     ")):
        probe(6, *month, body=SAMPLE.replace(old, new))
    for text, now in [(SAMPLE, date(2026, 5, 1)), ("", date(2026, 12, 1)),
                      (SAMPLE + SAMPLE.splitlines()[-1], date(2026, 12, 1))]:
        try:
            cli.parse(text, "2026-06", now)
        except ValueError:
            pass
        else:
            raise AssertionError("Future, empty or duplicate data accepted")
    probe(5, *month, failure=cli.nzfetch.FetchError("timeout"))
    probe(4, *month, failure=cli.nzfetch.Blocked("blocked"))
    limited = probe(4, *month, failure=cli.nzfetch.RateLimited("429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
