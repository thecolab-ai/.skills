#!/usr/bin/env python3
"""Offline checks for NZSL class cards and pagination and errors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import BODY, fixture


def invoke(code, args=(), body=BODY, error=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "fetch", return_value=body, side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"] == cli.URL
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check():
    fixture()
    result = invoke(0, ["--search", "Kapiti"])
    assert result["meta"]["paging_complete"] and "outdated" in result["meta"]["notice"]
    assert result["results"][0]["venue"] == "Example hall"
    for old, new in (("</html>", ""), ("<strong>2", "<strong>3"),
                     ("Course category:", "Topic:"),
                     ("classDate", "date"), ("<strong>2", "<strong>90")):
        invoke(6, body=BODY.replace(old, new))
    for old, new in (("2027", "2026"), ("8 sessions", "—"), ("$120", ""),
                     ("Example hall", "Example �"), ("$120", "<del>$120</del>"),
                     ("$120", '<span style="text-decoration:line-through">$120</span>')):
        broken = BODY.replace(old, new)
        partial = invoke(0, body=broken)
        meta = partial["meta"]
        assert meta["listed"] == 2 and meta["returned"] == meta["skipped_count"] == 1
        assert "Example class" in meta["skipped"][0] and "Skipped 1" in meta["notice"]
        assert partial["results"][0]["title"] == "Example workshop"
        invoke(6, ["--search", "Kapiti"], body=broken)
    invoke(6, body=BODY.replace("</html>", "Failed to load</html>"))
    invoke(6, body=BODY.replace("</html>", '<div class="classDate"></div></html>'))
    invoke(6, body=BODY.replace("</html>", "<a rel='next'>Next</a></html>"))
    invoke(6, body="")
    for args in (["--page", "2"], ["--search", " "], ["--search", "unlisted"]):
        invoke(2, args)
    head, first, last = BODY.split('<div class="classListings">')
    head += '<div class="classListings">'
    nav = '<nav class="pagination"><li class="active">Page {} current page</li>{}</nav></html>'
    next_link = '<a href="/learners/nzsl-class-listings?s=1" aria-label="Next">Next</a>'
    one = head + first + nav.format(1, next_link)
    two = head + last.split("</html>")[0] + nav.format(2, "")
    with patch.object(cli, "SIZE", 1), patch.object(cli.time, "sleep"):
        assert invoke(0, error=[one, two])["meta"]["pages"] == 2
        partial = invoke(0, error=[one.replace("1 session", "?"), two])
        assert partial["meta"]["pages"] == 2 and partial["meta"]["skipped_count"] == 1
        assert partial["results"][0]["venue"] == "Example hall"
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
                (one.encode(), "text/html", cli.URL + "/"), (two.encode(), "text/html", cli.URL)]):
            assert cli.run([])["error"]["code"] == 6
        invoke(6, error=[one, one])
        invoke(5, ["--search", "workshop"], error=[one, cli.nzfetch.FetchError("down")])
        invoke(6, error=[one, two.replace("<strong>2", "<strong>3")])
        invoke(6, error=[one.replace(next_link, "")])
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


def check_overview():
    tag = '<div class="classContent">'
    undated = ("<p><strong>Course overview:</strong><br />Beginners for 2024. Start Date: TBC. "
               "Friday 6.00pm - 7.00pm. Contact: Example contact</p>")
    page = BODY.replace(tag, tag + undated, 1)
    item, = invoke(0, ["--search", "Friday"], page)["results"]
    assert item["dates"] is None and "2024" in str(item["warnings"])
    assert "Date to be confirmed" in item["overview_facts"] and "Example contact" not in str(item)
    assert invoke(0, ["--search", "beginner"], page)["results"] == [item]
    short = BODY.replace("Example class", "Beg 1 - Units")
    assert invoke(0, ["--search", "beginner"], short)["results"][0]["title"] == "Beg 1 - Units"
    for query in ("Mōnday", "7:00 pm – 8:00 pm"):
        assert invoke(0, ["--search", query])["results"][0]["venue"] == "Example hall"
    marker = "<p><strong>Course cost:"
    overview = ("<p><strong>Course overview:</strong>Term 1 Dates: 10th February - 31st March<br />"
                "Time: Wednesdays (7:00pm - 8:01pm)</p>")
    page = BODY.replace(marker, overview + marker)
    item, = invoke(0, ["--search", "Wednesday"], page)["results"]
    assert item["times"] == ["7:00 pm - 8:00 pm"] and "Monday" in item["dates"]
    assert "8:01pm" in str(item["overview_facts"]) and "10th" in str(item["overview_facts"])
    assert {"Overview dates differ from listing", "Overview weekday differs from listing",
            "Overview times differ from listing"} <= set(item["warnings"])
    page = page.replace("10th", "15th").replace("31st", "30th").replace("8:01", "8:00")
    page = page.replace("Wednesdays", "Mondays").replace("Tuesday 30", "Monday 29").replace("30th", "29th")
    assert not any("Overview" in w for w in invoke(0, body=page)["results"][1]["warnings"])
    two_slots = page.replace("8:00pm)", "8:00pm) and Fridays (6:00pm – 7:00pm)")
    item, = invoke(0, ["--search", "Frīday"], two_slots)["results"]
    assert "Mondays" in str(item["overview_facts"]) and "Fridays" in str(item["overview_facts"])
    assert "Overview weekday differs from listing" in item["warnings"]
    venue = BODY.replace(tag, tag + "<p><strong>Course overview:</strong>Venue TBC</p>", 1)
    assert not invoke(0, body=venue)["results"][0]["overview_facts"]


def check_empty():
    zero = BODY.replace("<strong>2", "<strong>0")
    empty = zero.split('<div class="classListings">')[0] + "</html>"
    data = invoke(0, body=empty)
    assert data["results"] == [] and data["meta"]["listed"] == 0
    assert "No classes listed" in data["meta"]["notice"]
    invoke(6, body=empty.replace("There are currently", "Error currently"))
    invoke(6, body=empty.replace("</html>", '<div class="classContent"></div></html>'))
    invoke(6, body=zero)
    for marker in ("unavailable", "Something went wrong", "Bad Gateway", "<a aria-label='Next'>Next</a>"):
        invoke(6, body=empty.replace("</html>", marker + "</html>"))


if __name__ == "__main__":
    check_overview()
    check_empty()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
