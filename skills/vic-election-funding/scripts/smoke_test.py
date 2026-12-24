#!/usr/bin/env python3
"""Check all funding schedules and the overlapping year."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["page"]


def fixtures():
    def check(code, year="2026-27", page=PAGE, failure=None):
        with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
            data = cli.lookup([year], date(2026, 12, 23))
        assert data.get("error", {}).get("code", 0) == code, data.get("error")
        return data

    data = check(0)
    assert not data["meta"]["partial"] and data["meta"]["total"] == 74
    assert data["meta"]["latest_data"] == "2026-11-30" and data["meta"]["retrieved_at"].endswith("Z")
    assert [r["rate_aud"] for r in data["results"][:5]] == ["$1,290", "$5,190", "$7,740", "$10,380", "$15,480"]
    both = check(0, "2025-26")
    thresholds = [(r["schedule"], r["rate_aud"]) for r in both["results"] if r["item"] == cli.THRESHOLD]
    assert thresholds == [(cli.SCHEDULES[0], "$1,250"), (cli.SCHEDULES[1], "$1,240")]
    assert "Two schedules" in both["meta"]["note"]
    assert check(0, "2018-19")["results"][-2]["rate_aud"].endswith("Council candidates: $3")
    for damaged in (PAGE.replace("$1,290", "<del>$1,290</del>"), PAGE.replace("$5,190", "$5,19"),
                    PAGE.replace("for the 2nd", "", 1), PAGE.replace("Upper house", "Lower house", 1),
                    PAGE.replace("from 29 November 2026", "from November 2026", 1),
                    PAGE.replace("$1.28 per", "$1.28"), PAGE.replace("$7,740", "$�,740")):
        x = check(0, page=damaged)
        assert x["meta"]["partial"] and x["meta"]["skipped_count"] > 0 and x["meta"]["returned"] == 8
    shifted = PAGE.replace("</th>", "</th><td>2027-28</td>", 1).replace("$1,290</td>", "$1,290</td><th>$1,180</th>")
    check(6, page=shifted)
    check(6, page=PAGE.replace("<th>", '<th colspan="2">', 1))
    for value in ("<span hidden>$1,290</span>", '<span style="display: none">$1,290</span>',
                  "<!--$1,290-->", "$1,290</td><th>$1,180</th><td>"):
        x = check(0, page=PAGE.replace("$1,290", value))
        assert x["meta"]["partial"] and x["meta"]["returned"] == 8
        assert all(r["item"] != cli.THRESHOLD for r in x["results"])
    for bad in ("", PAGE[:-8], PAGE + '<a rel="next">', PAGE.replace("2026-11-30", "2026-06-30"),
                PAGE.replace("2026-11-30", "2026-12-24"), PAGE.replace("Part 12", "Part"),
                PAGE.replace("2025-26", "2026-27", 1)):
        check(6, page=bad)
    check(2, "2017-18")
    check(2, "2026-28")
    check(4, failure=cli.nzfetch.Blocked("403"))
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    assert check(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="15"))["error"]["retry_after"] == "15"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: years, historical labels, periods, units and network failures")
    data = cli.lookup(["2025-26"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert data["results"] and data["meta"]["paging_complete"]
    print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "skipped", data["meta"]["skipped_count"])
