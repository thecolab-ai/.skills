#!/usr/bin/env python3
"""Offline tests of the Opal trip download and coverage warnings."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures

RAW = SAMPLE.read_bytes()


def invoke(code, *argv, raw=RAW, size=None, file_format="CSV", failure=None, now=datetime(2026, 12, 23)):
    resource = dict(url=cli.URL, size=len(raw) if size is None else size, format=file_format,
                    description="Monthly data from April 2024")
    result = dict(name="opal-trips-all-modes", resources=[resource])
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
        cli.nzfetch, "fetch_json", return_value=dict(success=True, result=result), side_effect=failure
    ), patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "text/csv", cli.URL)), redirect_stdout(out):
        clock.now.return_value = now
        assert cli.main([*argv, "--json"]) == code, out.getvalue()[:300]
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    assert invoke(0, "--month", "2026-10", "--card", "ADULT")["meta"]["returned"] == 5
    assert invoke(0, "--mode", "Bus")["meta"]["returned"] == 2
    older = RAW.replace(b"Nov-2026", b"Dec-2024").replace(b"Oct-2026", b"Nov-2024")
    meta = invoke(0, "--mode", "light rail", raw=older)["meta"]
    assert meta["known_incomplete"] and "stale" in str(meta["warnings"])
    assert not invoke(0, "--mode", "train", raw=older)["meta"]["known_incomplete"]
    invoke(2, "--mode", "taxi")
    invoke(2, "--card", "absent")
    invoke(2, "--month", "2026-09")
    invoke(2, "--month", "2026-13")
    invoke(6, now=datetime(2026, 11, 3))
    invoke(6, raw=RAW.splitlines(keepends=True)[0])
    invoke(6, size=len(RAW)+1)
    invoke(6, file_format=None)
    invoke(6, raw=RAW.replace(b"Trip", b"Rides"))
    invoke(6, raw=RAW.replace(b"Oct-2026", b"Nov-2026"))
    invoke(6, raw=RAW.replace(b"Oct-2026", b"Sep-2026"))
    invoke(6, raw=RAW.replace(b"2587524.39", b""))
    invoke(4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="45"))
    assert limited["error"]["retry_after"] == "45"
    print(json.dumps(audit))
