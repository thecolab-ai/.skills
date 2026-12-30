#!/usr/bin/env python3
"""Offline council schedule checks and one live lookup."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(council, page, code=0, failure=None, year=2027, final=None):
    out = io.StringIO()
    url = final or cli.SOURCES.get(cli.normalise(council), ("", ""))[1]
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", url), side_effect=failure):
        clock.now.return_value = datetime(year, 6, 30, tzinfo=cli.NZ)
        assert cli.main([council, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_fixtures():
    for key, count in (("kapiti", 6), ("ruapehu", 11), ("mackenzie", 15)):
        page = (FIXTURES / (key + ".html")).read_text(encoding="utf-8")
        name = "Kāpiti Coast" if key == "kapiti" else key
        data = invoke(name, page)
        m, rows = data["meta"], data["results"]
        assert m["paging_complete"] and m["returned"] == m["total"] == len(rows) == count
        assert m["currency"] == "NZD" and m["latest_data"] == "2026/27" and not m["partial"]
        assert rows[0]["fee_nzd"] == "$15.25"
        if key == "kapiti":
            assert rows[0]["basis"] == "per hour" and "annual fee" in rows[2]["charge"]
            assert "cancelled" in m["conditions"] and m["page_updated"] == "2026-09-14"
            invoke(name, page.replace("per hour", "per day"), 6)
            invoke(name, page.replace("bond", ""), 6)
            invoke(name, page.replace("$12", "<del>$12</del>"), 6)
            invoke(name, page.replace("$23", "<s>$23</s>"), 6)
            invoke(name, page.replace("$23", ""), 6)
            invoke(name, page.replace("8 days", "days"), 6)
        elif key == "ruapehu":
            assert rows[2]["fee_nzd"] == "Upon request" and "minimum 4 hours" in m["conditions"]
            assert "Casual" in rows[3]["basis"] and "Regular" in rows[5]["basis"]
            assert m["schedule_url"].endswith("2026-27") and m["page_updated"] is None
            invoke(name, page.replace("Regular Users", "Other"), 6)
            invoke(name, page.replace("Casual Hire", "<s>Casual Hire</s>"), 6)
            invoke(name, page.replace("minimum 4 hours", "minimum hours"), 6)
            invoke(name, page.replace("refundable bond", ""), 6)
        else:
            assert rows[0]["basis"] == "(Per session)" and "per hour" in rows[0]["charge"]
            assert rows[4]["venue"] == "Lake Tekapo Community Hall" and "tea/coffee" in rows[4]["basis"]
            assert rows[-1]["venue"] == "Twizel Events Centre" and "Kitchen" in rows[-1]["basis"]
            invoke(name, page.replace("Commercial:", "Other:"), 6)
            for threshold in (8, 12, 16):
                rule = f"user with {threshold} or more pre-bookings"
                assert rule in m["conditions"]
                for broken in ("", "user with or more pre-bookings", "user with 0 or more pre-bookings",
                               "user with 10 or more", "user with 10 pre-bookings"):
                    invoke(name, page.replace(rule, broken), 6)
            for definition in ("Not for profit groups", "Groups working for profit", "Not for"):
                invoke(name, page.replace(definition, "", 1), 6)
            tiered = page.split("<h4>Lake Tekapo", 1)[1]
            for row in re.findall(r"<tr>.*?</tr>", tiered, re.S):
                if "<sup>" not in row:
                    continue
                result = invoke(name, page.replace(tiered, tiered.replace(row, "", 1)))
                assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
                assert result["meta"]["returned"] == count - 1
                assert cli.clean(row).split()[0] in result["meta"]["skipped"][0]
            invoke(name, page.replace("<p>Unless", "<p hidden>Unless"), 6)
        shared = {"kapiti": "$23", "ruapehu": "minimum 4 hours", "mackenzie": "8 or more"}[key]
        invoke(name, page.replace(shared, f"<span hidden>{shared}</span>"), 6)
        invoke(name, page.replace("<table", "<table hidden", 1), 6)
        priced = [m for m in re.finditer(r"<tr>.*?</tr>", page, re.S)
                  if "$15.25" in m[0] or "Upon request" in m[0]]
        assert len(priced) == count
        for i, match in enumerate(priced):
            hidden = invoke(name, page[:match.start()] + page[match.start():].replace("<tr>", "<tr hidden>", 1))
            assert hidden["results"] == rows[:i] + rows[i+1:]
            assert hidden["meta"]["partial"] and hidden["meta"]["skipped_count"] == 1
        missing = re.sub(r"<td\b[^>]*>\s*\$15\.25\s*</td>", "", page, count=1)
        for changed in (missing, page.replace("$15.25", '<span style="display: none">$15.25</span>', 1),
                        page.replace("$15.25", '<span style="visibility:hidden">$15.25</span>', 1),
                        page.replace("$15.25", "<!--$15.25-->", 1), page.replace("$15.25", "<del>$15.25</del>", 1),
                        page.replace("$15.25", "pending", 1)):
            data = invoke(name, changed)
            assert data["meta"]["partial"] and rows[0]["charge"] in data["meta"]["skipped"][0]
            assert data["results"] == rows[1:]
        for bad in ("", page[:-12], page.replace("2026", "2025"), page.replace("2026", "2027"),
                    page.replace("15.25", "15.25</td><td>12"), page + '<a rel="next">', page + page):
            invoke(name, bad, 6)
    invoke("unknown", "", 2)
    invoke("kapiti", "", 4, cli.nzfetch.Blocked("403"))
    invoke("ruapehu", "", 5, cli.nzfetch.FetchError("timeout"))
    limited = invoke("mackenzie", "", 4, cli.nzfetch.RateLimited("429", retry_after="45"))
    assert limited["error"]["retry_after"] == "45"


def main():
    check_fixtures()
    print("[PASS] fixture venue tables, fee years and errors")
    result = cli.lookup(["mackenzie"])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return 0
    assert "error" not in result and not result["meta"]["partial"], result
    assert result["meta"]["total"] == len(result["results"]) and result["results"]
    print("[PASS] live Mackenzie hall hire fees", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
