#!/usr/bin/env python3
"""Check date grouping, printed times and the Commission page."""
from datetime import date, datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["page"]


def fixtures():
    def check(code, text=None, page=PAGE, failure=None):
        with patch.object(cli, "read_page", return_value=page, side_effect=failure):
            data = cli.lookup(["--contains", text] if text is not None else [], date(2026, 12, 23))
        assert data.get("error", {}).get("code", 0) == code, data.get("error")
        return data

    data = check(0)
    assert data["meta"]["latest_data"] == "2026-12-18" and data["meta"]["retrieved_at"].endswith("Z")
    assert not data["meta"]["partial"] and data["meta"]["returned"] == 7
    dates = check(0, "POSTAL")["results"]
    assert [r["date"] for r in dates] == ["2027-01-12", "2027-03-08", "2027-03-25"]
    assert len(dates[1]["events"]) == 4 and dates[1]["events"][-1] == "6pm: Postal vote applications close"
    assert check(0, "declaration")["results"][0]["events"][0].startswith("Estimated")
    assert check(0, "Election day")["results"][0]["events"][0] == "8am – 6pm: Election day"
    for damaged in (PAGE.replace("Tuesday, 12", "Sunday, 12"), PAGE.replace("8am – ", ""),
                    PAGE.replace("6pm: Receipt", "pm: Receipt"), PAGE.replace("1pm:", "13pm:"),
                    PAGE.replace("Declared", "<del>Declared</del>"), PAGE.replace("Postal vote", "Postal �ote", 1)):
        x = check(0, page=damaged)
        assert x["meta"]["partial"] and x["meta"]["skipped_count"] == 1 and x["meta"]["returned"] == 6
    block = PAGE.rindex('<li class="timeline-list-event ', 0, PAGE.index("Thursday, 25 March"))
    hidden = PAGE[:block] + PAGE[block:].replace("timeline-list-event ", "timeline-list-event d-none ", 1)
    check(6, "receipt of postal", hidden)
    visible = check(0, page=hidden)
    assert visible["meta"]["skipped_count"] == 1 and visible["meta"]["returned"] == 6
    check(6, page=PAGE.replace("<ol ", "<!--<ol ").replace("</ol>", "</ol>-->"))
    assert cli.sydney_today(datetime(2027, 9, 22, 13, 30, tzinfo=timezone.utc)) == date(2027, 9, 22)
    assert cli.sydney_today(datetime(2027, 2, 22, 13, 30, tzinfo=timezone.utc)) == date(2027, 2, 23)
    check(2, " ")
    check(2, "nonexistent")
    check(6, "nonexistent", PAGE.replace("Tuesday, 12", "Sunday, 12"))
    for bad in ("", PAGE[:-8], PAGE + '<a rel="next">', PAGE.replace("2027 NSW", "2023 NSW"),
                PAGE.replace("18 December 2026", "24 December 2026"), PAGE.replace("timeline-list", "other")):
        check(6, page=bad)
    check(4, failure=cli.nzfetch.Blocked("403"))
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    assert check(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="15"))["error"]["retry_after"] == "15"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: dates, time ranges, provisional wording, network failures")
    data = cli.lookup([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert len(data["results"]) == data["meta"]["returned"] and data["meta"]["paging_complete"]
    print("[PASS] live", data["meta"]["latest_data"], data["meta"]["total"], "days")
