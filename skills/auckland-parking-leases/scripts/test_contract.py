#!/usr/bin/env python3
"""Check reduced AT markup with synthetic prices and locations."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/leases.html").read_text(encoding="utf-8")


def query(body=PAGE, *args, final=cli.URL):
    reply = (body.encode(), "text/html", final) if isinstance(body, str) else body
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), patch.object(cli, "datetime") as clock:
        clock.now.return_value = datetime(2026, 12, 20)
        return cli.run([*args, "--json"])


def fixtures():
    assert "365 days" in query(PAGE.replace("2026", "2024"))["meta"]["warning"]
    data = query()
    first, closed = data["results"]
    assert data["meta"]["latest_data"] == "2026-09-27" and data["meta"]["retrieved_at"].endswith("Z")
    assert data["meta"]["listed"] == data["meta"]["total"] == 2
    assert first["monthly_options"] == ["Allocated: $25", "Micro: $12."]
    assert first["details"][-1] == "Hours: weekends only."
    assert closed["monthly_options"] is None and closed["notices"] == ["Temporary closure"]
    assert closed["description"][-1] == "Accessible spaces remain."
    for term in ("village", "One", "mania", "wharf"):
        assert query(PAGE, term)["results"] == [first]
    assert query(PAGE, "east")["results"] == [first, closed]


def lease_search():
    first, closed = query()["results"]
    for term in ("Micro", "allocated", "$25", "weekends only"):
        assert query(PAGE, term)["results"] == [first]
    assert query(PAGE, "temporary closure")["results"] == [closed]
    assert query(PAGE.replace("$25", "$250"), "$25")["error"]["code"] == 2
    assert query(PAGE.replace("$25", "$25.50"), "$25")["error"]["code"] == 2
    prices = PAGE.replace("Allocated:", "Reserved unallocated:")
    assert query(prices, "allocated")["error"]["code"] == 2
    assert query(prices, "reserved unallocated")["results"][0]["name"] == first["name"]

    for before, after, skipped, kept in (
        ("prices", "fees", first, closed), ("$25", "", first, closed),
        ("Micro: $12.", "Unavailable", first, closed), ("is closed", "is available", closed, first),
        ("</a>Two car", "</a>Three car", closed, first),
    ):
        page = PAGE.replace(before, after)
        data = query(page)
        assert data["results"] == [kept]
        meta = data["meta"]
        assert meta["total"] == 1 and meta["listed"] == 2 and not meta["paging_complete"]
        assert meta["skipped_count"] == 1 and meta["skipped"] == [skipped["index_label"]]
        assert "Skipped 1" in meta["warning"] and skipped["index_label"] in meta["warning"]
        assert query(page, skipped["name"])["error"]["code"] == 6
    missing = PAGE[:PAGE.index("<h3>")] + PAGE[PAGE.index('<h3><a id="two"'):]
    assert query(missing)["results"] == [closed]
    assert query(missing)["meta"]["skipped"] == [first["index_label"]]


def missing_area_site():
    page = PAGE.replace('<p><a href="#two"', '</at-accordion-section><at-accordion-section>'
                        '<at-accordion-toggle>West</at-accordion-toggle><p><a href="#two"')
    page = page[:page.index('<h3><a id="two"')] + '<h2>West</h2>Last updated ' + page[page.index('<time'):]
    data = query(page)
    assert data["results"] == query()["results"][:1]
    assert data["meta"]["skipped"] == ["Two car park"] and not data["meta"]["paging_complete"]
    assert query(page, "West")["error"]["code"] == 6


def pagination():
    for more in ('<a rel="alternate next" href="/list/2">Next</a>', '<button>Load more</button>',
                 '<a href="/leases/page/2">Next</a>'):
        assert query(PAGE.replace("</html>", more + "</html>"))["error"]["code"] == 6


def hostile():
    empty = (PAGE.split("<at-accordion>")[0] + "<at-accordion></at-accordion>Last updated <time"
             + PAGE.split("Last updated <time")[1])
    assert query(PAGE.replace("</html>", '<a href="?view=list&amp;page=2">More</a>' + "</html>"))["error"]["code"] == 6
    assert query(final=cli.URL + "/")["results"]
    assert query(final=cli.URL.rsplit("/", 1)[0])["error"]["code"] == 6
    result = query(empty)
    assert result["results"] == [] and result["meta"]["listed"] == 0
    assert "No lease car parks listed" in result["meta"]["warning"]
    for body in ("", empty.replace("</html>", "Service unavailable</html>"), PAGE[:-10], PAGE.replace("2026", "2027"),
                 empty.replace("</html>", "502 Bad Gateway</html>"),
                 PAGE.replace("27/09", "28/09"), empty.replace("</html>", "Access denied</html>"),
                 PAGE.replace('id="two"', 'id="one"'), PAGE.replace("East", "West", 1),
                 PAGE.replace("</html>", '<a rel="next"></a></html>')):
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
    lease_search()
    missing_area_site()
    pagination()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
