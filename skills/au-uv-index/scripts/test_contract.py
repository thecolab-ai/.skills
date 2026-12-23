#!/usr/bin/env python3
"""Offline CLI and ARPANSA XML checks."""
import io
import json
import sys
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))
from contract_test import audit_skill  # noqa: E402

XML = (ROOT / "tests/fixtures/stations.xml").read_text(encoding="utf-8")
NOW = datetime(2026, 2, 1, 10, 2, tzinfo=timezone.utc)


def invoke(code, *args, xml=XML, failure=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=xml, side_effect=failure), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.return_value = NOW
        assert cli.main(["latest", *args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] == cli.SOURCE_URL
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def check_fixture():
    data = invoke(0)
    assert data["meta"]["latest_data"] == "2026-02-01T10:00Z"
    assert data["meta"]["feed_stations"] == 2 and data["meta"]["paging_complete"]
    assert [r["uv_index"] for r in data["results"]] == [0.0, 3.7]
    assert invoke(0, "--station", "EXA")["results"] == data["results"][1:]
    assert invoke(0, "--station", "test bay")["results"] == data["results"][:1]
    stale = invoke(0, xml=XML.replace("09:59", "09:30"))
    assert stale["meta"]["unavailable"] == 1
    assert stale["results"][1]["uv_index"] is None
    offline = invoke(0, xml=XML.replace(">ok<", ">NA<"))
    assert offline["results"][0]["uv_index"] is None
    assert offline["results"][0]["observed_at"] is None
    invoke(2, "--station", "bay")
    invoke(2, "--wrong")
    for bad in ("", "<stations/>", XML[:-30], XML.replace("index>", "level>"),
                XML.replace("3.7", "NaN"), XML.replace("09:59", "12:00"),
                XML.replace("exa", "tby"), XML.replace("</stations>", "<next/></stations>")):
        invoke(6, xml=bad)
    invoke(4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
