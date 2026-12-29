#!/usr/bin/env python3
"""Offline Adelaide Oval listing tests."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import CARDS, PAGE, fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=tz)


def check(code, *args, page=PAGE, error=None, final=cli.URL):
    with patch.object(cli, "datetime", Clock), redirect_stdout(io.StringIO()) as out, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final), side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    fixture()
    data = check(0, "--date", "2027-04-10")
    assert data["meta"]["paging_complete"] and data["meta"]["listed"] == 3 and len(data["results"]) == 2
    for day in ("08", "10", "11"):
        row, = check(0, "--date", "2027-02-" + day, "--find", "shield")["results"]
        assert row["first_start"].startswith("2027-02-08")
    check(2, "--date", "2027-02-12")
    check(2, "--date", "2027-02-30")
    check(2, "--find", "absent")
    check(2, "--page", "2")
    check(6, final=cli.URL + "moved/")
    cricket, = check(0, "--find", "Cricket")["results"]
    assert cricket["event_types"] == ["cricket"]
    quoted = PAGE.replace("""'["cricket"]'""", '"[&quot;cricket&quot;]"')
    assert check(0, "--find", "shield", page=quoted)["results"] == [cricket]
    check(6, page=PAGE + '<a href="?page=2" class="next page-numbers">Next</a>')
    check(6, page=PAGE.replace(CARDS[0], '<div itemprop="event"></div>' + CARDS[0]))
    assert check(0, "--find", "Stādium–Club")["results"] == data["results"]
    for vs in ("vs", "vs.", "versus"):
        assert check(0, "--find", f"“Cārlton” {vs} Melbourne")["results"] == data["results"][:1]
    for bad in ("", PAGE[:-7], PAGE.replace(CARDS[1], ""),
                PAGE.replace('itemprop="startDate"', 'itemprop="other"'), PAGE + '<a rel="next">'):
        check(6, page=bad)
    for odd, count in ((PAGE.replace(CARDS[2], CARDS[1]), 1), (PAGE.replace("Monday", "Tuesday"), 1),
                       (PAGE.replace("11<strong>", "07<strong>"), 1), (PAGE.replace("2027-04", "2027-02"), 2),
                       (PAGE.replace("1:05 pm", "1:30 pm", 1), 1), (PAGE.replace('["cricket"]', '{}'), 1),
                       (PAGE.replace("startDate", "other", 1), 1), (PAGE.replace("NSW", "N\ufffdW"), 1),
                       (PAGE.replace("NSW", "N&#xfffd;W"), 1)):
        partial = check(0, page=odd)
        assert len(partial["results"]) == 3 - count and partial["meta"]["partial"]
        assert partial["meta"]["listed"] == 3 and partial["meta"]["skipped_count"] == count
        assert all(item["title"] and item["reason"] for item in partial["meta"]["skipped"])
    missing = check(6, "--find", "cricket", page=PAGE.replace("Monday", "Tuesday"))
    assert missing["meta"]["skipped"][0]["title"] == cricket["title"]
    with patch.object(Clock, "now", return_value=datetime(2028, 1, 1)):
        check(6)
    check(4, error=cli.nzfetch.Blocked("403"))
    limited = check(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    check(5, error=cli.nzfetch.FetchError("timeout"))
    print("[PASS] spans, filters, stale calendars, changed cards, limits and outages")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    page = PAGE.replace("".join(CARDS), "")
    blank = page.replace(">3</strong>", ">0</strong>")
    check(6, page=PAGE + '<link rel="nofollow next" href="?page=2">')
    empty = check(0, page=blank)
    assert empty["results"] == [] and empty["meta"]["listed"] == 0
    assert "No events listed" in empty["meta"]["notice"]
    check(6, page=blank + '<link rel="next">')
    check(6, page=blank + CARDS[0])
    check(6, page=blank.replace("</section>", "Unavailable</section>"))
    check(6, page="Service unavailable" + blank)
    check(6, page=page)
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    raise SystemExit(main())
