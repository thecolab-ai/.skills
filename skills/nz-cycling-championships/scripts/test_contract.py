#!/usr/bin/env python3
"""Check national listings and missing, expired or changed date labels offline."""
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/events.html").read_text()


def check(*args, page=PAGE, failure=None, code=0):
    with patch.object(cli, "read_source", return_value=page, side_effect=failure):
        doc = cli.lookup([*args])
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    assert doc.get("error", {}).get("code", 0) == code, doc
    if code:
        assert not doc["results"]
    return doc


def fixtures():
    data = check("--search", "road")
    first, second, nrs = data["results"]
    assert first["url"] == second["url"] and first["name"] != second["name"]
    assert second["date_label"] == "16 - 18 April 2027"
    assert not nrs["years_printed"] and "31 July-1 August" in nrs["date_label"]
    assert data["meta"]["partial"] and data["meta"]["total"] == 4
    assert "Date pending" in check("--search", "bmx")["results"][0]["caveats"]


def tests():
    fixtures()
    assert check("--search", "and Titles")["results"][0]["name"].endswith("North Island Titles")
    page = PAGE.replace("BMX New Zealand", "Mountain Bike NZ")
    for query in ("Mountāin Bi", "Bike NZ", "MTB New Zealand"):
        assert check("--search", query, page=page)["meta"]["returned"] == 1
    for printed, query in (("Marathon MTB", "marathon mountain–bike"),
                           ("Enduro MTB", "mountain biking"),
                           ("Cyclocross", "cyclo-cross"),
                           ("Omnium &amp; Madison", "omnium and madison"),
                           ("BMX New Zealand", "BMX NZ")):
        page = PAGE.replace("BMX New Zealand", printed)
        row, = check("--search", query, page=page)["results"]
        assert row["name"] == printed.replace("&amp;", "&") + " North Island Titles"
        assert row["date_label"] == "2027 Dates TBC"
    blank = PAGE.split('<div class="grid-gallery__item-container ')[0] + "</div></section></body></html>"
    damaged = check(page=PAGE.replace("item-title", "unknown"), code=6)
    assert damaged["meta"]["skipped_count"] == 4 and damaged["meta"]["total"] == 4
    check(page=PAGE.replace("<section>", "<template><section>").replace("</section>", "</section></template>"), code=6)
    check(page=blank, code=6)
    with patch.object(cli.nztime, "now") as now:
        now.return_value.year = 2028
        assert "Listed year has passed" in check("--search", "road")["results"][0]["caveats"]
    assert "Listed year has passed" in cli.parse(PAGE, 2028)[0][0]["caveats"]
    for term in ("", " ", "\u0304", "missing"):
        check("--search", term, code=2)
    for page in ("", PAGE[:-9], PAGE.replace("National Events,", "Club,"),
                 PAGE.replace("</html>", '<a rel="next">Next</a></html>')):
        check(page=page, code=6)
    missing = PAGE.replace("2027 Dates TBC", "")
    assert check(page=missing)["results"][-1]["date_label"] is None
    for page in [PAGE.replace('href="/nrs/', 'href="//other.invalid/'),
                 PAGE.replace("19-20 June", "<del>19-20 June</del>"), PAGE.replace("NRS", "\ufffd")]:
        meta = check(page=page)["meta"]
        assert meta["returned"] == 3 and meta["skipped_count"] == 1 and meta["partial"]
        assert meta["skipped"][0].startswith("card 3")
        check("--search", "nrs", page=page, code=6)
    check(failure=cli.nzfetch.Blocked("403"), code=4)
    check(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = check(failure=cli.nzfetch.RateLimited("429", retry_after="45"), code=4)
    assert limited["error"]["retry_after"] == "45"


def check_redirects():
    for final, code in ((cli.URL.rstrip("/"), 0), (cli.BASE, 6)):
        reply = PAGE.replace(cli.URL, final) if not code else PAGE
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(reply.encode(), "text/html", final)):
            assert cli.lookup([]).get("error", {}).get("code", 0) == code


if __name__ == "__main__":
    check_redirects()
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    tests()
    raise SystemExit(run_contract_test(ROOT))
