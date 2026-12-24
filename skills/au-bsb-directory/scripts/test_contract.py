#!/usr/bin/env python3
"""Offline CLI contract and BSB checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import assert_empty_text, audit_skill
from smoke_test import check_fixtures


def invoke(args, source, expected):
    options = {"side_effect": source} if isinstance(source, Exception) else {"return_value": (source, "", "")}
    with patch.object(cli.nzfetch, "fetch_bytes", **options) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        output = io.StringIO()
        with redirect_stdout(output):
            code = cli.main([*args, "--json"])
        result = json.loads(output.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result["meta"]["source_url"].startswith(cli.BASE)
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        if source is None:
            fetch.assert_not_called()
        else:
            fetch.assert_called_once()
        return result


def check():
    raw = check_fixtures()
    args = ["000001"]
    result = invoke(args, raw, 0)
    assert result["meta"]["latest_data"] == "2026-12-01"
    assert result["meta"]["complete_file"] and result["meta"]["total"] == 3
    assert list(result["results"][0]["listed_streams"]) == list("PEHN")
    assert invoke(["000-003"], raw, 0)["results"][0]["owner_code"] == "T&C"
    invoke(["000004"], raw, 2)
    lines = raw.splitlines(keepends=True)
    zero = lines[0] + lines[-1].replace(b"): 3", b"): 0")
    empty = invoke(args, zero, 0)
    assert empty["results"] == [] and empty["meta"]["total"] == 0 and "exists is unknown" in empty["meta"]["notice"]
    with patch.object(cli, "lookup", return_value=empty):
        assert_empty_text(cli.main, args, "exists is unknown")
    invoke(args, lines[0] + lines[-1], 6)
    for invalid in ("1", "000 001", "000-00A", "0000010"):
        invoke([invalid], None, 2)
    assert "35 days" in invoke(args, raw.replace(b"01 Dec 2026", b"01 Oct 2026"), 0)["meta"]["notice"]
    for bad in (b"", raw + raw, raw[:-1], raw[:113], raw.replace(b"000-003", b"000-002"),
                raw.replace(b"PEHN", b"EPHN"), raw.replace(b"PEHN", b"    "),
                raw.replace(b"2026", b"2027"),
                raw.replace(b"): 3", b"): 4"), raw.replace(b"2000", b"2xxx")):
        invoke(args, bad, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-bsb-directory", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
