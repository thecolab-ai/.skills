#!/usr/bin/env python3
"""Offline SALT, provenance and error checks."""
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
            cli.nzfetch, "fetch_json", return_value=body, side_effect=failure):
        code = cli.main(["search", *argv, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_search():
    smoke_test.check_fixture()
    rows = smoke_test.sample("tenancies")
    args = ["tenancies"]
    result = invoke(["rent control", "--house", "LC", "--kind", "bill", "--limit", "1"], rows)
    assert result["meta"]["total"] == 3 and result["meta"]["matched"] == 2
    assert result["meta"]["source_url"].endswith("keywords=rent&keywords=control")
    assert result["meta"]["next_offset"] == 1 and result["meta"]["latest_data"] == "2026-09-02"
    assert invoke([*args, "--offset", "1"], rows)["results"][0]["kind"] == "Motion"
    assert invoke([*args, "--house", "HA"], rows, expected=2)["meta"]["warnings"]
    missing = invoke(["housing"], smoke_test.sample("housing"))
    assert len(missing["meta"]["warnings"]) == 2 and missing["results"][-1]["introduced"] is None
    for bad in (["  "], [*args, "--house", "Senate"], [*args, "--kind", "act"], [*args, "--limit", "0"]):
        invoke(bad, expected=2)
    for title in ("", "  ", None):
        untitled = invoke(args, [dict(rows[0], title=title), *rows[1:]])
        assert untitled["results"][1]["title"] is None and untitled["meta"]["warnings"]
        assert untitled["meta"]["matched"] == 3 and not untitled["meta"]["partial"]
    empty = invoke(args, [])
    assert empty["results"] == [] and empty["meta"]["total"] == 0
    assert "no hits" in empty["meta"]["warnings"][0]
    partial = invoke(args, rows + [{}])
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
    assert partial["meta"]["skipped"][0]["row"] == 4 and len(partial["results"]) == 3
    invoke([*args, "--house", "HA"], rows + [{}], expected=6)
    for malformed in ({}, rows * 2, [dict(rows[0], type="Act")],
                      [dict(rows[0], dateIntroduced="2099-12-01T00:00:00")],
                      [dict(rows[0], fullHouse="Other")], [dict(rows[0], title=7)]):
        invoke(args, malformed, expected=6)
    invoke(args, failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke(args, failure=cli.nzfetch.FetchError("unavailable"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(args, failure=limited, expected=4)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_search()
        report["checks"].append("SALT sessions, labels, missing dates, filters and failures")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
