#!/usr/bin/env python3
"""Verify sale cards, access restrictions, fallback suburbs and paging."""
import html
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/page.html").read_text(encoding="utf-8")
ARGS = ("example", "--page", "2")


def check(reply, code=0, args=ARGS):
    out = io.StringIO()
    with patch.object(cli, "fetch_text", side_effect=[reply]), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith(cli.BASE)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"]
    return data


def check_partial():
    assert cli.suburb_slug(" “Māngere–Bridge” ") == "mangere-bridge"
    assert cli.suburb_slug("St Mary’s Bay") == "st-marys-bay"
    raw = cli.attribute(PAGE, "listings-json")
    first = json.loads(raw)[0]
    good = dict(first, Car=2, NextOpenHome="2027-01-02T10:30:00")

    def mixed(second):
        return PAGE.replace(html.escape(raw), html.escape(json.dumps([good, second])))

    other = dict(first, SourceRefNo=2222, RelativeUrl=first["RelativeUrl"].replace("1111", "2222"))
    data = check(mixed(dict(other, Car=0)))
    row, second = data["results"]
    assert row["car_spaces"] == 2 and row["next_open_home"] == good["NextOpenHome"]
    assert second["car_spaces"] is None and second["next_open_home"] is None
    assert check(mixed(dict(other, Car=None)))["results"] == [row, second]
    restricted = dict(first, IsPartiallyHidden=True)
    assert check(mixed(restricted))["results"] == [row]
    for bad in (None, {}, dict(other, Sold=True), dict(other, Suburb="Elsewhere"),
                dict(other, Car=-1), dict(other, NextOpenHome="unavailable")):
        data = check(mixed(bad))
        assert data["results"] == [row]
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == meta["excluded_on_page"] == 1
        skip, = meta["skipped"]
        assert skip["position"] == 2 and skip["name"] == ("Listing 2222" if bad else "Card 2")
    check(mixed(first), 6)
    # A fallback page with multiple unrelated suburbs is not a partial suburb search.
    fallback = [good, dict(other, Suburb="Elsewhere"), dict(other, SourceRefNo=3333, Suburb="Another")]
    page = PAGE.replace(html.escape(raw), html.escape(json.dumps(fallback)))
    page = page.replace("PageSize&quot;: 2", "PageSize&quot;: 3").replace("3 - 4 of 5", "4 - 6 of 7")
    fallback_page = page.replace("ItemCount&quot;: 5", "ItemCount&quot;: 7")
    check(fallback_page, 2)
    with patch.object(cli, "fetch_text", return_value=fallback_page):
        assert "skipped" not in cli.run(ARGS)["meta"]
    assert check(PAGE)["meta"]["skipped_count"] == 0
    slug = PAGE.replace("Example", "St Marys Bay").replace("example", "st-marys-bay")
    assert check(slug, args=["St Mary’s Bāy", "--page", "2"])["results"][0]["reference"] == 1111
    with patch.object(cli, "fetch_text", return_value=mixed({})), redirect_stdout(io.StringIO()) as out:
        assert cli.main(ARGS) == 0
    assert "Skipped Card 2" in out.getvalue() and "car spaces 2" in out.getvalue()


def check_fixtures():
    data = check(PAGE)
    row, = data["results"]
    assert row["street"] == "1 Sample Road" and row["sale_terms"] == "$123,000"
    assert row["bedrooms"] == 2 and row["bathrooms"] is None and row["land_area"] == "500m²"
    assert check(PAGE.replace("/house/1111", "/1111"))["results"][0]["reference"] == 1111
    meta = data["meta"]
    assert meta["excluded_on_page"] == 1 and meta["reported_total"] == 5
    assert meta["next_page"] == 3 and not meta["paging_complete"] and not meta["complete"]
    assert meta["source_url"].endswith("/suburb=example/page=2")
    final = PAGE.replace("5 properties", "4 properties").replace("ItemCount&quot;: 5", "ItemCount&quot;: 4")
    final = final.replace("/properties/residential/for-sale/suburb=example/page=3", "")
    assert check(final)["meta"]["paging_complete"]
    check(PAGE.replace("&quot;Example&quot;", "&quot;Another&quot;"), 2)
    check(PAGE.replace("Any price", "Below $500,000"), 6)
    check(PAGE, 2, ["example", "--page", "0"])
    check(PAGE, 2, ["example"])
    check(PAGE, 2, ["../other"])
    for a, b in (("Bath", "Baths"), ("Sale In", "Rent In"), ("3 - 4", "1 - 2"), ("page=3", "page=4"),
                 ("</html>", ""), ("IsFirstLookLocked", "Other"), ("$123,000", ""), ("house/1111", "house/2"),
                 ("Sold&quot;: false", "Sold&quot;: true"), ("IsFirstLookListing&quot;: false", "IsFirstLookListing&quot;: true"),
                 ("IsPartiallyHidden&quot;: false", "IsPartiallyHidden&quot;: true")):
        check(PAGE.replace(a, b, 1), 6)
    check("", 6)
    check(cli.nzfetch.Blocked("blocked"), 4)
    check(cli.nzfetch.FetchError("unavailable"), 5)
    assert check(cli.nzfetch.RateLimited("429", retry_after="45"), 4)["retry_after"] == "45"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    url = cli.BASE + "/suburb=waiouru"
    for final in (cli.BASE, url + "/page=2", url.replace("waiouru", "other")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "", final)):
            assert cli.run(["waiouru"])["error"]["code"] == 6
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "", url + "/")):
            assert cli.main(["waiouru"] + flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "No sale listings displayed" in out.getvalue()
    check(empty, 6, ["waiouru", "--page", "2"])
    check(empty.replace("| Waiouru |", "| Anywhere |"), 6, ["waiouru"])
    check(empty.replace("summary=", "old-summary="), 6, ["waiouru"])
    check(empty.replace("</html>", "</template></html>").replace("<bntt-", "<template><bntt-"), 6, ["waiouru"])
    check(empty.replace('[is-user-authenticated]="false"', '[is-user-authenticated]="true"'), 6, ["waiouru"])
    check(PAGE.replace(' heading=', ' [is-not-found]="true" heading='), 6)
    for bad in (empty.replace("null", "&quot;5 properties&quot;"), empty.replace('NextPageUrl&quot;:&quot;', 'NextPageUrl&quot;:&quot;/next'),
                empty.replace("In Waiouru", "In Other"), empty.replace("</bntt", "Unavailable</bntt"),
                empty.replace("CurrentPage&quot;:0", "CurrentPage&quot;:1"), empty.replace("[is-not-found]", "other"),
                empty.replace("</html>", "Maintenance</html>")):
        check(bad, 6, ["waiouru"])


if __name__ == "__main__":
    check_empty()
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        check_partial()
        result["checks"].append("sale listings, hidden records, suburb fallback and paging")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
