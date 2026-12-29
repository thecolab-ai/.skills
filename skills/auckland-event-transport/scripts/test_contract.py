#!/usr/bin/env python3
"""Check reduced AT markup with synthetic event cards."""
from datetime import date
from pathlib import Path
import re
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/events.html").read_text(encoding="utf-8")


def query(body=PAGE, *args, final=cli.URL):
    reply = (body.encode(), "text/html", final) if isinstance(body, str) else body
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), patch.object(cli, "local_date") as clock:
        clock.return_value = date(2026, 12, 20)
        return cli.run([*args, "--json"])


def fixtures():
    assert "90 days" in query(PAGE.replace("2026-12-01", "2025-12-01").replace("01/12/2026", "01/12/2025"))["meta"]["warning"]
    data = query()
    first, second = data["results"]
    assert data["meta"]["latest_data"] == "2026-12-01" and data["meta"]["retrieved_at"].endswith("Z")
    assert data["meta"]["listed"] == data["meta"]["total"] == 2
    assert first["venue"] is None and first["listed_date_passed"] and first["title_year_conflict"]
    assert first["address"] == "Central & South" and first["travel_notice"] == "Normal fares"
    assert not second["listed_date_passed"] and not second["title_year_conflict"]
    assert second["time"] == "Doors 4.30pm" and second["travel_notice"] == "Ticket includes bus"
    for term in ("arena", "Fin", "example"):
        assert query(PAGE, term)["results"] == [second]


def check_cards():
    guide = '<div id="venue-42"><a href="/bus-train-ferry/event-transport/guide"><h3>Arena</h3></a></div>'
    with_guide = PAGE.replace('<div id="venues">', '<div id="venues">' + guide)
    first, second = query(with_guide)["results"]
    assert first["venue_guide"] is None and second["venue_guide"] == cli.URL + "/guide"
    for other in (guide + guide, guide.replace("Arena", "Arena East"), guide.replace('href="/', 'href="//other/')):
        assert query(with_guide.replace(guide, other))["results"][1]["venue_guide"] is None
    for bad in (PAGE.replace("Friday", "Monday"), PAGE.replace("25 December", "32 December"),
                PAGE.replace("Ticket includes bus", ""), PAGE.replace("icon-ticket", "icon-price"),
                PAGE.replace("Final", "End", 1)):
        data = query(bad)
        meta = data["meta"]
        assert data["results"] == [first] and meta["partial"] and not meta["paging_complete"]
        assert meta["listed"] == 2 and meta["total"] == meta["skipped_count"] == 1
        assert meta["skipped_events"] == ["13 (Final)"] and "Final" in meta["warning"]
        assert query(bad, "arena")["error"]["code"] == 6
        assert "All listed dates" not in meta["warning"]
    bad = PAGE.replace("Normal fares", "3pm")
    assert query(bad, "Final")["meta"]["skipped_events"] == ["12 (Evening 2025)"]
    # Both cards link to the same details, even if one fare is unreadable.
    duplicate = bad.replace("transport/b", "transport/a")
    assert query(duplicate, "Final")["error"]["code"] == 6
    ambiguous = with_guide.replace(guide, guide + guide.replace('href="/', 'href="//other/'))
    assert query(ambiguous)["results"][1]["venue_guide"] is None


def hostile():
    assert "dates have passed" in query(PAGE.replace("25 December", "4 December"))["meta"]["warning"]
    empty = re.sub(r'<div id="event-12">.*?(?=</div><div id="venues")', "", PAGE, flags=re.S)
    empty = re.sub(r'createSearchBox\("event", \[.*?\],', 'createSearchBox("event", [],', empty)
    assert query(PAGE.replace("</html>", '<a href="?view=list&amp;page=2">More</a>' + "</html>"))["error"]["code"] == 6
    assert query(final=cli.URL + "/")["results"]
    assert query(final=cli.URL.rsplit("/", 1)[0])["error"]["code"] == 6
    result = query(empty)
    assert result["results"] == [] and result["meta"]["listed"] == 0
    assert "No events listed" in result["meta"]["warning"]
    for body in ("", empty.replace("</html>", "Service unavailable</html>"), PAGE[:-10], PAGE.replace("2026", "2027"),
                 PAGE.replace("01/12", "02/12"), PAGE.replace("transport/b", "transport/a"),
                 PAGE.replace('event-12', 'event-11'), PAGE.replace('event-13', 'event-12'),
                 PAGE.replace("Normal fares", "3pm").replace("icon-ticket", "icon-price"),
                 PAGE.replace('</html>', '<a rel="next"></a></html>'),
                 PAGE[:PAGE.index('<div id="event-13"')] + PAGE[PAGE.index('<div id="venues"'):]):
        result = query(body)
        assert not result["results"] and result["error"]["code"] == 6
    for term in (" ", "absent", "--invalid"):
        assert query(PAGE, term)["error"]["code"] == 2
    assert query(cli.nzfetch.Blocked("block"))["error"]["code"] == 4
    assert query(cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = query(cli.nzfetch.RateLimited("429", retry_after="45"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "45"


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    fixtures()
    check_cards()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
