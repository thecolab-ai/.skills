#!/usr/bin/env python3
"""Offline checks for Massey scholarship links and overviews."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import MAP, SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(code, *args, page=SAMPLE, xml=MAP):
    out = io.StringIO()
    now = datetime(2026, 12, 24, tzinfo=cli.nztime.NZ)
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[xml, page]) as fetch, redirect_stdout(out), \
            patch.object(cli.nztime, "now", return_value=now):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    for call in fetch.call_args_list:
        assert call.kwargs["allowed_hosts"] == {cli.HOST}
        assert call.args[0] in (cli.MAP, cli.ROOT + "sample-award/")
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    check_fixture()
    assert invoke(0, "search")["meta"]["indexed"] == 2
    assert invoke(0, "search", "grant MAORI")["results"][0]["slug"] == "māori-grant"
    assert invoke(0, "search", "nothing")["results"] == []
    partial = invoke(0, "search", xml=MAP.replace("grant/", "grant/extra/"))
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
    assert len(partial["results"]) == 1
    invoke(2, "search", " ")
    invoke(2, "award", "../other")
    invoke(2, "award", "unknown")
    for xml in (MAP[:-20], "<sitemapindex/>", "blocked"):
        invoke(6, "search", xml=xml)
    args = ["award", "sample-award"]
    full = invoke(0, *args)
    assert full["meta"]["latest_data"] == "2026-03-02" and not full["meta"]["partial"]
    assert full["results"][0]["overview"]["Status"] == "Closed"
    for page in ("", SAMPLE[:-15], SAMPLE.replace("sample-award", "wrong"),
                 SAMPLE.replace("Status:", "Title:"), SAMPLE.replace("Value:", "Status:"),
                 SAMPLE.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke(6, *args, page=page)
    for page in (SAMPLE.replace("2027", "2024"), SAMPLE.replace("Closed", "Open"),
                 SAMPLE.replace("Value:", "Other:"), SAMPLE.replace("1 March", "30 February")):
        assert invoke(0, *args, page=page)["meta"]["partial"]
    invoke(4, *args, page=cli.nzfetch.Blocked("403"))
    invoke(5, *args, xml=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, *args, page=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    checks()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
