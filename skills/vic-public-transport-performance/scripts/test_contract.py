#!/usr/bin/env python3
"""Offline catalogue, by-line metrics and failure paths."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLES, fixtures

RAW = (SAMPLES / "train.csv").read_bytes()


def invoke(code, *argv, raw=RAW, size=None, failure=None, now=datetime(2026, 12, 23)):
    uid, stem = cli.FILES["train"]
    url = f"{cli.BASE}{uid}/download/{stem}_by_month_and_line.csv"
    entry = dict(id=uid, url=url, format="CSV", size=len(raw) if size is None else size)
    catalog = dict(success=True, result=dict(name=cli.DATASET, resources=[entry]))
    output = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
        cli.nzfetch, "fetch_json", return_value=catalog, side_effect=failure
    ), patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "text/csv", url)), redirect_stdout(output):
        clock.now.return_value = now
        assert cli.main(["train", *argv, "--json"]) == code, output.getvalue()[:300]
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    else:
        assert data["meta"]["source_url"] == url
    return data


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    assert invoke(0)["meta"]["latest_data"] == "2026-11"
    assert invoke(0, now=datetime(2027, 2, 1))["meta"]["warnings"]
    combined = RAW + RAW.splitlines(keepends=True)[1].replace(b"November", b"October")
    data = invoke(0, "--month", "2026-10", raw=combined)
    assert data["meta"]["latest_data"] == "2026-11" and data["meta"]["total"] == 1
    assert invoke(0, raw=combined)["meta"]["total"] == 2
    invoke(2, "--line", "unknown")
    invoke(2, "--month", "2026-13")
    invoke(2, "--month", "2026-09")
    invoke(6, now=datetime(2026, 11, 1))
    invoke(6, raw=RAW.splitlines(keepends=True)[0])
    invoke(6, raw=RAW, size=len(combined))
    invoke(6, raw=combined.replace(b"October", b"September"))
    invoke(6, raw=combined.replace(b"October", b"November"))
    invoke(6, raw=RAW.replace(b"Line", b"Mode"))
    invoke(6, raw=RAW.replace(b"99.6", b"199.6"))
    invoke(4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="45"))
    assert limited["error"]["retry_after"] == "45"
    print(json.dumps(audit))
