#!/usr/bin/env python3
"""Offline council selection, document link and freshness checks."""
import json
from unittest import TestCase
from unittest.mock import patch

from smoke_test import HTML, INDEX, ROOT, cli, fixture_checks, invoke
from contract_test import audit_skill


def hostile_checks():
    for value in (" ", "Sample", "Missing", "../city"):
        assert invoke(value)[0] == 2
    assert "366 days" in invoke(index=INDEX.replace("2026", "2024"))[1]["meta"]["warning"]
    for bad in ("", INDEX[:-15], INDEX.replace("2026", "2027"),
                INDEX.replace("sample-coast", "sample-city"), INDEX.replace("urlset", "sitemapindex")):
        assert invoke(index=bad)[0] == 6
    for bad in ("", HTML[:-15], HTML.replace("Local plans", "Local news"), HTML.replace("sample-city", "other"),
                HTML.replace(".pdf", ".jpg"), HTML.replace("Sample City", "Other City"),
                HTML.replace("Local plans and guides</h2>", "Local plans and guides</h2>Service unavailable"),
                HTML + '<a rel="next">Next</a>'):
        assert invoke(page=bad)[0] == 6
    assert invoke(page=HTML + '<a href="?page=2" REL = "nofollow next">More</a>')[0] == 6
    assert invoke(index=cli.nzfetch.Blocked("403"))[0] == 4
    assert invoke(page=cli.nzfetch.FetchError("timeout"))[0] == 5
    code, data = invoke(page=cli.nzfetch.RateLimited("429", retry_after="120"))
    assert code == 4 and data["error"]["retry_after"] == "120"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_names_and_context():
    for query in ("The Sample City", "Sāmple–City Council", "“SampleCity”", "Sample City LGA"):
        assert invoke(query)[0] == 0
    page = HTML.replace("sample-city", "city-sample").replace("Sample City", "City Of Sample")
    with patch.object(cli, "fetch", side_effect=[INDEX.replace("sample-city", "city-sample"), page]):
        assert cli.lookup(["City of Sample"])["meta"]["area"] == "City Of Sample"
    code, data = invoke()
    assert code == 0 and data["meta"]["total"] == len(data["results"]) == 2
    assert data["meta"]["river_catchments"] == ["A & B"]
    insight, = data["meta"]["flood_insights"]
    assert insight["title"] == "Sample River" and insight["url"].endswith("/0123456789abcdef0123456789abcdef")
    meta = invoke(page=HTML.replace("arcgis.com", "example.org"))[1]["meta"]
    assert meta["flood_insights"] == [] and meta["skipped"] == ["Sample River"] and meta["skipped_count"] == 1


def check_skips():
    for bad, label in ((HTML.replace("Sample plan", ""), "card 2"),
                       (HTML.replace("www.nsw.gov.au", "example.com"), "Sample plan"),
                       (HTML.replace("sample.pdf", "other.jpg"), "Sample guide"),
                       (HTML.replace("www.nsw.gov.au/test/second.pdf", "www.ses.nsw.gov.au/sites/default/files/sample.pdf"),
                        "Sample plan"),
                       (HTML.replace("www.nsw.gov.au", "[bad"), "Sample plan"),
                       (HTML.replace('target="_blank">Sample guide', 'target="other">Sample guide'), "Sample guide")):
        code, data = invoke(page=bad)
        assert code == 0 and len(data["results"]) == data["meta"]["returned"] == 1
        meta = data["meta"]
        assert meta["skipped_count"] == 1 and label in meta["skipped"][0] and label in meta["warning"]
    bad = INDEX.replace("<lastmod>2026-11-24T10:37:16+11:00</lastmod>", "")
    code, data = invoke(index=bad)
    assert code == 0 and "sample-coast" in data["meta"]["warning"]
    assert invoke("sample-coast", index=bad)[0] == 6
    for bad in (INDEX.replace("sample-coast", "sample/coast"),
                INDEX.replace("<loc>https://www.ses.nsw.gov.au/local-information/sample-coast</loc>", "")):
        code, data = invoke(index=bad)
        assert code == 0 and data["meta"]["skipped"] == ["sitemap entry 2"]
        assert invoke("missing", index=bad)[0] == 6


def check_pagination():
    for pager in ('<a href="?page=2">2</a>', '<nav class="nsw-pagination pager">2</nav>',
                  '<a href="/local-information/sample-city?sort=name&amp;page=1">More</a>'):
        assert invoke(page=HTML.replace("</html>", pager + "</html>"))[0] == 6
    unrelated = '<a href="/news?page=2">Older news</a>'
    assert invoke(page=HTML.replace("</html>", unrelated + "</html>"))[0] == 0


def check_duplicate_insights():
    card = HTML[HTML.index('<div class="nsw-card__title">'):HTML.index('<div class="nsw-component-wrapper">')]
    code, data = invoke(page=HTML.replace(card, card + card))
    assert code == 0 and len(data["meta"]["flood_insights"]) == 1
    assert data["meta"]["skipped"] == ["Sample River"] and data["meta"]["total"] == 2


def check_exact_slug():
    index = INDEX.replace("sample-coast", "the-sample-city")
    page = HTML.replace("sample-city", "the-sample-city").replace("Sample City", "The Sample City")
    with patch.object(cli, "fetch", side_effect=[index, page]):
        data = cli.lookup(["the-sample-city"])
    assert data["meta"]["source_url"] == cli.PREFIX + "the-sample-city" and len(data["results"]) == 2


def check_redirects():
    url = cli.INDEX
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "", url + "/#top")):
        assert cli.fetch(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "", url + "/other")):
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch(url)


if __name__ == "__main__":
    check_pagination()
    check_duplicate_insights()
    check_exact_slug()
    check_names_and_context()
    check_skips()
    check_redirects()
    import re
    page = re.sub(r'<div class="nsw-card__title">.*?</div>', "", HTML, flags=re.S)
    assert invoke(page=page)[0] == 6
    for slug in ("botany-bay", "sydney-harbour", "far-west"):
        area = f"unincorporated-{slug}-area"
        page = (ROOT / f"tests/fixtures/empty-{slug}.html").read_text()
        index = INDEX.replace("sample-city", area)
        with patch.object(cli, "fetch", side_effect=[index, page]):
            data = cli.lookup([area])
        assert data["results"] == [] and "No local plans listed" in data["meta"]["warning"]
        for bad in (page.replace("Local Flood Insights", "Unavailable"), page.replace("</html>", ""),
                    page.replace("views-element-container", "other", 1), page.replace("</html>", "guide.pdf</html>")):
            with patch.object(cli, "fetch", side_effect=[index, bad]):
                assert cli.lookup([area])["error"]["code"] == 6
    report = audit_skill(ROOT)
    fixture_checks()
    hostile_checks()
    report["checks"].append("local_plans")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
