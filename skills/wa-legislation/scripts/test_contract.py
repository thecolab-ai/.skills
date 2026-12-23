#!/usr/bin/env python3
"""Offline register, provenance and error checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=tz)


def invoke(argv, body="", failure=None, expected=0):
    out = io.StringIO()
    with patch.object(cli, "datetime", Clock), redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_text", return_value=body, side_effect=failure):
        code = cli.main([*argv, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_register():
    smoke_test.check_fixture()
    text = smoke_test.sample("actsall_r")
    args = ["search", "residential tenancies"]
    result = invoke(args, text)
    assert result["meta"]["total"] == result["meta"]["matched"] == 2
    assert "latest_data" not in result["meta"]
    assert "Western Australian Legislation" in result["meta"]["attribution"]
    miss = invoke(["search", "residential missing"], text)
    assert miss["results"] == [] and miss["meta"]["warnings"]
    assert miss["meta"]["matched"] == 0 and miss["meta"]["total"] == 2
    assert miss["meta"]["paging_complete"]
    invoke(args, text.split("<tbody>")[0] + "<tbody></tbody></table></html>", expected=6)
    for bad in (["lookup", "../a123"], ["search", ""], ["search", "Xyz"], ["search", "A"]):
        invoke(bad, expected=2)
    for malformed in ("", text[:-12], text.replace("Act No", "Ref"),
                      text.replace("citation alive", "unknown"), text.replace(" - R", " - C"),
                      text.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke(args, malformed, expected=6)
    lookup = ["lookup", "a693"]
    act = smoke_test.sample("law_a693")
    assert invoke(lookup, act)["meta"]["latest_data"] == "2026-04-29"
    assert invoke(lookup, act.replace("2026", "2099"))["meta"]["warnings"]
    for malformed in (act.replace("a693", "a1"), act.replace("Apr", "Aprx"),
                      act.replace("Current", "Other"), act.replace(".pdf", ".htm"),
                      act.replace("Currency start", "Dated"), act[:-20]):
        invoke(lookup, malformed, expected=6)
    invoke(args, failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke(args, failure=cli.nzfetch.FetchError("unavailable"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(args, failure=limited, expected=4)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_register()
        report["checks"].append("Index coverage, ID, date and document consistency, source errors")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
