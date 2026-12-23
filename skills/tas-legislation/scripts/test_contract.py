#!/usr/bin/env python3
"""Offline feed, provenance and error checks."""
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
        code = cli.main(["recent", *argv, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_feeds():
    smoke_test.check_fixture()
    text = smoke_test.sample("rules")
    args = ["rules"]
    result = invoke([*args, "--title", "conservation"], text)
    assert result["meta"]["total"] == 3 and result["meta"]["matched"] == 1
    assert "Tasmanian Legislation website" in result["meta"]["attribution"]
    miss = invoke([*args, "--title", "ZzzzzNonexistentRule"], text)
    assert miss["results"] == [] and miss["meta"]["warnings"]
    assert miss["meta"]["total"] == 3 and miss["meta"]["matched"] == 0
    assert miss["meta"]["paging_complete"] and "Other publications unknown" in miss["meta"]["warnings"][0]
    invoke(args, text.split("<entry>")[0] + "</feed>", expected=6)
    assert result["meta"]["latest_data"] == "2026-12-23"
    assert result["meta"]["feed_updated"].endswith("+10:00")
    invoke(args, text.replace("2026", "2020"), expected=6)
    invoke([*args, "--title", " "], expected=2)
    invoke(["unknown"], expected=2)
    invoke(["acts"], text, expected=6)
    for malformed in ("", text[:-10], text.replace("<entry>", "<entryX>"),
                      text.replace("Published:", "Commenced:"),
                      text.replace("sr-2026-103", "sr-2026-102"),
                      text.replace("23 December", "22 December"),
                      text.replace("</feed>", '<link rel="next"/></feed>'),
                      text.replace("+10:00", "+09:00"), text.replace("2026", "2999"),
                      text.replace("/view/html/", "/other/")):
        invoke(args, malformed, expected=6)
    invoke(args, failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke(args, failure=cli.nzfetch.FetchError("unavailable"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(args, failure=limited, expected=4)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_feeds()
        report["checks"].append("Atom types, version links, stale dates and outages")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
