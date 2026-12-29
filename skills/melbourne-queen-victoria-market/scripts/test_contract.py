#!/usr/bin/env python3
"""Exercise sitemap coverage and trader extraction without network access."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import run_contract_test

NS = "http://" + cli.SITEMAP_NAMESPACE_LOCATION
DATE = SAMPLE["date"]
ID = SAMPLE["id"]
URL = cli.PROFILES + ID + "/"
PAGE = SAMPLE["profile"]
MAP = f'<sitemap><loc>{cli.MAP}</loc><lastmod>{DATE}</lastmod></sitemap>'
INDEX = (f'<sitemapindex xmlns="{NS}"><sitemap><loc>{cli.ROOT}other.xml</loc></sitemap>'
         f'{MAP}</sitemapindex>')
ENTRIES = "".join(f"<url><loc>{u}</loc><lastmod>{DATE}</lastmod></url>"
                  for u in (cli.PROFILES, URL, cli.PROFILES + "sample-bakery/"))
DOC = f'<urlset xmlns="{NS}">{ENTRIES}</urlset>'


def invoke(*args, index=INDEX, doc=DOC, page=PAGE):
    with patch.object(cli, "fetch", side_effect={cli.INDEX: index, cli.MAP: doc, URL: page}.__getitem__):
        return cli.read(args)


def check_cases():
    data = invoke("search", "sample")
    assert data["meta"]["indexed"] == data["meta"]["returned"] == 2 and data["meta"]["paging_complete"]
    assert invoke("search", "sample&#8217; café")["results"][0]["trader_id"] == ID
    assert invoke("search", "SAMPLE Café")["results"][0]["trader_id"] == ID
    data = invoke("stall", ID)
    assert not data["meta"]["partial"] and data["results"][0]["location_lines"][1] == "Sunday: B Shed 7"
    no_location = PAGE[:PAGE.index("<li>")] + PAGE[PAGE.index("</ul>"):]
    data = invoke("stall", ID, page=no_location)
    assert data["meta"]["partial"] and data["results"][0]["location_lines"] is None
    for args in (["stall", "no"], ["stall", "../"], ["search", "  "], ["search", "None"], ["shop", ID]):
        assert invoke(*args)["error"]["code"] == 2


def check_title_search():
    page = PAGE.replace("Sample Caf&#233;", "Sample Caf&#233; &#8211; West Hall")
    term = "‘Sāmple Cafe’ – West Hall"
    result = invoke("search", term, page=page)
    assert result["results"], result
    assert result["results"][0]["trader_id"] == ID
    assert result["results"][0]["location_lines"] == ["Thursday: A Shed 3", "Sunday: B Shed 7"]
    assert invoke("search", term)["error"]["code"] == 2
    assert invoke("search", term, page=page.replace(ID, "other"))["error"]["code"] == 6
    branches = DOC.replace("sample-bakery", ID + "-east")
    with patch.object(cli, "fetch", side_effect=[INDEX, branches, page, "Maintenance"]):
        data = cli.read(["search", term])
    assert data["results"][0]["name"] == "Sample Café – West Hall"
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
    assert ID + "-east" in data["meta"]["skipped"][0]
    with patch.object(cli, "read", return_value=data), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["search", term]) == 0
    assert "Skipped | 1 | sample-cafe-east" in out.getvalue()
    replies = [(INDEX.encode(), "application/xml", cli.INDEX),
               (branches.encode(), "application/xml", cli.MAP),
               (page.encode(), "text/html", URL),
               (page.encode(), "text/html", cli.ROOT)]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
        assert cli.read(["search", term])["error"]["code"] == 6
    extra = "".join(f"<url><loc>{cli.PROFILES}{ID}-{n}/</loc><lastmod>{DATE}</lastmod></url>" for n in range(2))
    with patch.object(cli, "fetch", side_effect=[INDEX, branches.replace("</urlset>", extra + "</urlset>")]):
        assert cli.read(["search", term])["error"]["code"] == 2


def check_partial():
    for bad in (f"<loc>{cli.PROFILES}bad-date/</loc><lastmod>?</lastmod>", "<lastmod>?</lastmod>",
                f"<loc>https://example.org/shop/</loc><lastmod>{DATE}</lastmod>"):
        doc = DOC.replace("</urlset>", f"<url>{bad}</url></urlset>")
        data = invoke("search", "sample", doc=doc)
        assert len(data["results"]) == 2 and data["meta"]["skipped_count"] == 1
        assert data["meta"]["partial"] and not data["meta"]["paging_complete"]
        assert "bad-date" in data["meta"]["skipped"][0] or "Entry 4" in data["meta"]["skipped"][0]
        assert invoke("search", "missing", doc=doc)["error"]["code"] == 6
    dup = DOC.replace("</urlset>", f"<url><loc>{URL}</loc><lastmod>{DATE}</lastmod></url></urlset>")
    data = invoke("search", "sample", doc=dup)
    assert data["meta"]["skipped_count"] == 2 and data["results"][0]["trader_id"] == "sample-bakery"
    assert invoke("stall", ID, doc=dup)["error"]["code"] == 6
    newer = dup.rsplit(DATE, 1)
    assert invoke("search", "sample", doc="2025-03-01T00:00:00Z".join(newer))["error"]["code"] == 6
    for when in ("before", "after"):
        invalid = f"<url><loc>{URL}</loc><lastmod>?</lastmod></url>"
        doc = DOC.replace(ENTRIES, invalid + ENTRIES if when == "before" else ENTRIES + invalid)
        data = invoke("search", "sample", doc=doc)
        assert [row["trader_id"] for row in data["results"]] == ["sample-bakery"], data
        assert data["meta"]["skipped_count"] == 2
        assert invoke("stall", ID, doc=doc)["error"]["code"] == 6


def check_bad():
    for index in ("", INDEX.replace(MAP, MAP + MAP.replace("sitemap.xml", "sitemap2.xml")),
                  INDEX.replace(MAP, ""), INDEX.replace(DATE, "2099-12-01T10:00:00Z")):
        assert invoke("search", "sample", index=index)["error"]["code"] == 6
    for doc in (DOC[:-10], DOC.replace(ENTRIES, ""),
                DOC.replace(URL, cli.PROFILES), DOC.replace(DATE, "2024-01-01T12:00:00Z", 1),
                DOC.replace("lastmod", "date"), DOC.replace("sample-bakery", ID)):
        assert invoke("search", "sample", doc=doc)["error"]["code"] == 6
    for page in (PAGE.replace("B Shed 7", "<del>B Shed 7</del>"), "", PAGE[:-8], PAGE.replace("<h1", "<h2"), PAGE.replace(ID, "other"),
                 PAGE.replace('em"', 'em2"'), PAGE.replace("info-list", "other")):
        assert invoke("stall", ID, page=page)["error"]["code"] == 6
    for error, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
                        (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        out = io.StringIO()
        with patch.object(cli, "fetch", side_effect=[INDEX, DOC, error]), redirect_stdout(out):
            assert cli.main(["stall", ID, "--json"]) == code
        data = json.loads(out.getvalue())
        assert not data["results"] and data["error"]["code"] == code
        if isinstance(error, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "30"


def check_empty():
    empty = DOC.split("</url>", 1)[0] + "</url></urlset>"
    assert invoke("search", "sample", doc=empty)["error"]["code"] == 6
    replies = [(INDEX.encode(), "application/xml", cli.INDEX),
               (DOC.encode(), "application/xml", cli.MAP),
               (PAGE.encode(), "text/html", URL.rstrip("/"))]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
        assert cli.read(["stall", ID])["results"][0]["trader_id"] == ID
    for pos, (body, content_type, _) in enumerate(replies):
        changed = replies[:pos] + [(body, content_type, cli.ROOT)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=changed):
            assert cli.read(["stall", ID])["error"]["code"] == 6
    for bad in (empty.replace(DATE, "2024-01-01T12:00:00Z"), empty.replace("</urlset>", "Unavailable</urlset>"),
                DOC.replace("<url>", "<item>").replace("</url>", "</item>")):
        assert invoke("search", "sample", doc=bad)["error"]["code"] == 6

if __name__ == "__main__":
    check_empty()
    check_fixture()
    check_cases()
    check_title_search()
    check_partial()
    check_bad()
    print("[PASS] index, locations, malformed and split listings, source failures")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
