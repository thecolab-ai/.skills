#!/usr/bin/env python3
"""Check pricing context, repeated tables and failure modes offline."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import TOURS, CLASSIC, PRIVATE, fixtures
from contract_test import audit_skill


def query(*args, listing=TOURS, detail=CLASSIC, code=0, final=None):
    def reply(url, **kwargs):
        page = listing if url == cli.URL else detail
        if isinstance(page, Exception):
            raise page
        return page.encode(), "text/html", final or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith("https://")
    if code:
        assert data["results"] == []
    return data


def check():
    fixtures()
    import re
    grid = '<div class="grid -wrap activity-grid-wrap" >' + TOURS.replace("</html>", "</div></html>")
    listing = re.sub("<article .*?</article>", "", grid, flags=re.S)
    empty = query(listing=listing)
    assert empty["results"] == [] and "No tours listed" in empty["meta"]["note"]
    query(listing=listing.replace("</div>", "Unavailable</div>"), code=6)
    query(final=cli.URL + "?page=2", code=6)
    query(final=cli.URL.rstrip("/"))
    query(final=cli.URL.removesuffix("tours/"), code=6)
    slug = "albatross-classic"
    query(slug, final=cli.URL, code=6)
    blank = re.sub(r'<div class="customer-type prices__list">.*?</div>', "", CLASSIC, flags=re.S)
    empty = query(slug, detail=blank)
    assert empty["results"] == [] and "No fares listed" in empty["meta"]["note"]
    query(slug, detail=blank.replace("</div>", "Unavailable</div>"), code=6)
    query(slug, detail=blank + CLASSIC[CLASSIC.index("<div"):], code=6)
    for hidden in ("<!--{}-->", "<script>{}</script>"):
        query(listing=hidden.format(TOURS.removesuffix("</html>")) + "Unavailable</html>", code=6)
    query(slug, detail=blank.replace("prices-table", "broken"), code=6)
    assert query()["meta"]["price_date"] is None
    private = query("private-royal-tour", detail=PRIVATE)
    assert query("“Privāte—Albatross Tour”", detail=PRIVATE)["results"] == private["results"]
    assert query("Albatross Classic", detail=CLASSIC.replace("CLASSIC", "CLĀSSIC"))["results"][0]["visitor"] == "Adults"
    query(" ’ ", code=2)
    query(slug, listing=listing, code=6)
    with_text = TOURS.replace("</h4>", '</h4><div class="block prose activity__summary"><p>Fort &amp; birds</p></div>', 1)
    card = query(slug, listing=with_text)["meta"]["listing"]
    assert card["summary"] == "Fort & birds" and card["tour_types"] == ["Albatross Tours"]
    assert private["meta"]["from_price_matches"] == ["Additional Person"]
    group = private["results"][0]
    assert group["visitor"] == "Group" and group["conditions"] == "1-4 Person(s)" and group["price_nzd"] == "328.28"
    assert group["group_notes"] == ["Suitable for groups of up to FOUR people."]
    for invalid in ("", "not-a-tour", "../fake", "--page"):
        query(invalid, code=2)
    for page in ("", TOURS[:-9], TOURS.replace("activity-single", "broken"), TOURS + '<a rel="next">'):
        query(listing=page, code=6)
    start = TOURS.index('<span class="activity__price">')
    end = TOURS.index('<span class="activity__metadata">')
    missing = query(listing=TOURS[:start] + TOURS[end:])
    assert missing["meta"]["partial"] and "Classic" in missing["meta"]["skipped"][0]
    assert [r["slug"] for r in missing["results"]] == ["private-royal-tour"]
    broken = TOURS.replace("71.55", "?")
    meta = query(listing=broken)["meta"]
    assert meta["partial"] and meta["returned"] == 1 and "Classic" in meta["skipped"][0]
    query(slug, listing=broken, code=6)
    selected = query("private-royal-tour", listing=broken, detail=PRIVATE)["meta"]
    assert selected["partial"] and selected["listing_skipped_count"] == 1
    assert "Classic" in selected["listing_skipped"][0] and selected["skipped_count"] == 0
    for page in (PRIVATE, CLASSIC.replace("NZ$", "US$"), CLASSIC.replace("price__amount", "changed"),
                 CLASSIC.replace("ALBATROSS CLASSIC", "OTHER"), CLASSIC[:-8]):
        query(slug, detail=page, code=6)
    duplicate = CLASSIC[CLASSIC.index("<div"):]
    assert query(slug, detail=CLASSIC + duplicate)["meta"]["total"] == 3
    conflict = CLASSIC.replace("Family of 3", "Adults").replace("2A + 1C (Ages 5-17)", "Ages 18+")
    query(slug, detail=conflict, code=6)
    query(slug, detail=conflict + conflict[conflict.index("<div"):], code=6)
    query(listing=TOURS + """<a rel = 'nofollow next' href="?page=2">More</a>""", code=6)
    reordered = re.sub(r'(<div class="customer-type prices__list">.*?</div>)\s*'
                       r'(<div class="customer-type prices__list">.*?</div>)', r'\2\1', duplicate, count=1, flags=re.S)
    assert query(slug, detail=CLASSIC + reordered)["results"] == query(slug)["results"]
    unlabeled = CLASSIC.replace("<h3>Adults</h3>", "")
    partial = query(slug, detail=unlabeled)
    assert partial["meta"]["skipped_count"] == 1
    assert [r["visitor"] for r in partial["results"]] == ["Family of 3", "Infants"]
    damaged = query(slug, detail=unlabeled + duplicate)
    assert damaged["meta"]["skipped_count"] == 1 and "Adults" in damaged["meta"]["skipped"][0]
    shorter = re.sub(r'<div class="customer-type prices__list">.*?</div>', "", duplicate, count=1, flags=re.S)
    partial = query(slug, detail=shorter + CLASSIC)
    assert partial["meta"]["skipped_count"] == 1 and "Adults" in partial["meta"]["skipped"][0]
    assert [r["visitor"] for r in partial["results"]] == ["Family of 3", "Infants"]
    for page in (CLASSIC.replace("71.55", "<del>71.55</del>"),
                 CLASSIC.replace("71.55", "<s>71.55</s>"),
                 CLASSIC.replace('<span class="price__amount">71.55</span>', ""),
                 CLASSIC + duplicate.replace("71.55", "17.55"), CLASSIC.replace("Ages 18+", ""),
                 CLASSIC.replace("NZ$", "$", 1), CLASSIC.replace("71.55", "71.55 to 92.50")):
        meta = query(slug, detail=page)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and "Adults" in meta["skipped"][0]
    failure = query(slug, detail=cli.nzfetch.FetchError("timeout"), code=5)
    assert failure["meta"]["source_url"] == "https://albatross.org.nz/albatross-classic/"
    query(listing=cli.nzfetch.Blocked("403"), code=4)
    limited = query(listing=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    check()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
