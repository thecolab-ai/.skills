#!/usr/bin/env python3
"""Check Southern Woods page boundaries, product association and failure modes."""
import html
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, SEARCH, URL, fixtures
from contract_test import audit_skill


def query(*args, page=PAGE, code=0):
    if not args:
        args = ("plant", "apple-braeburn")
    reply = (page.encode(), "text/html", URL if args[0] == "plant" else cli.page_url(args[1], 1)) if isinstance(page, str) else page
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    return data


def duplicated_key():
    raw, = re.findall(r'data-product_variations="([^"]+)"', PAGE)
    items = json.loads(html.unescape(raw))
    items.append(items[1])
    return PAGE.replace(raw, html.escape(json.dumps(items))).replace('data-total="2"', 'data-total="3"')


def check():
    fixtures()
    data = query()
    assert data["meta"]["latest_data"] == "2026-12-23T11:56:11+00:00"
    first, second = PAGE.index('<div class="pot-size-variation"'), PAGE.index('<div class="pot-size-variation selected"')
    end = PAGE.index("\n", second)
    reordered = PAGE[:first] + PAGE[second:end] + PAGE[first:second] + PAGE[end:]
    assert query(page=reordered)["results"] == data["results"]
    notice = PAGE.split("<form")[0] + '<div data-total="0"><div class="variation-out-of-stock">Not growing</div></div>'
    assert query(page=notice)["results"] == [{"notice": "Not growing"}]
    for page in ("", PAGE[:800], PAGE.replace("2026-", "2099-"), PAGE.replace('data-total="2"', 'data-total="1"'),
                 PAGE.replace('NZ$ (inc GST)', 'NZ$ (ex GST)'), PAGE.replace("apple-braeburn", "other"),
                 notice.replace("Not growing", "")):
        query(page=page, code=6)
    for page in (PAGE.replace("67.50", "pending"), PAGE.replace("75.00", "0.00"),
                 PAGE.replace('data-backorder="true"', 'data-backorder="false"'),
                 PAGE.replace("data-attribute=", "data-missing=", 1)):
        partial = query(page=page)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["results"] == data["results"][1:]
    missing = query(page=PAGE.replace('<div class="pot-size">10L Planter Bag - Rootstock M116</div>', ''))
    assert missing["results"] == data["results"][1:] and "10l-planter" in missing["meta"]["skipped"][0]
    duplicates = query(page=duplicated_key())
    assert duplicates["results"] == data["results"][:1]
    assert duplicates["meta"]["partial"] and duplicates["meta"]["skipped_count"] == 2
    search = ("search", "apple")
    damaged = query(*search, page=SEARCH.replace('woocommerce-loop-product__title', 'other', 1))
    assert damaged["meta"]["partial"] and "Braeburn" in damaged["meta"]["skipped"][0]
    assert [r["slug"] for r in damaged["results"]] == ["apple-yarlington-mill"]
    duplicate = SEARCH.replace("apple-yarlington-mill", "apple-braeburn")
    query(*search, page=duplicate, code=6)
    extra = SEARCH[SEARCH.index("<li"):SEARCH.index("</li>") + 5].replace("Braeburn", "Other")
    repeated = SEARCH.replace("<nav", extra + "<nav").replace("3 results", "4 results")
    partial = query(*search, page=repeated)
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 2
    assert partial["results"] == damaged["results"]
    cards = SEARCH.replace("</h2>", '</h2><div class="product-common-name">Fruiting Apple</div>', 1)
    first, second = query(*search, page=cards)["results"]
    assert first["common_name"] == "Fruiting Apple" and second["common_name"] is None
    # The source sometimes prints 10 and links to 10, but labels it Page 11.
    mislabelled = SEARCH.replace('aria-label="Page 2"', 'aria-label="Page 3"')
    assert query(*search, page=mislabelled)["meta"]["pages"] == 2
    query(*search, page=SEARCH.replace("/page/2/", "/page/3/", 1), code=6)
    query(*search, page=SEARCH.replace("?s=apple", "?s=other", 1), code=6)
    found = query(*search, page=SEARCH)["meta"]
    assert not found["paging_complete"] and found["next_url"] == cli.page_url("apple", 2)
    query(*search, "--page", "2", page=SEARCH, code=6)
    query(*search, page=SEARCH.split("<li")[0] + "<h2>Oh No! No products were found.</h2>", code=6)
    for page in (SEARCH[:-10], SEARCH.replace("3 results", "2 results"), SEARCH.replace("apple", "other"),
                 SEARCH.replace("next page-numbers", "other")):
        query(*search, page=page, code=6)
    for args in [("plant", "../../"), ("search", " "), (*search, "--page", "0"), ("buy", "apple")]:
        query(*args, code=2)
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    assert "Unknown plant slug" in query("plant", "missing", page=missing, code=2)["error"]["message"]
    assert "out of range" in query(*search, "--page", "99", page=missing, code=2)["error"]["message"]
    rejected = cli.nzfetch.UnexpectedReply("HTTP 410")
    rejected.status = 410
    query(page=rejected, code=6)
    delayed = cli.nzfetch.FetchError("HTTP 404 after rate limit")
    delayed.status = 404
    delayed.retry_after = "30"
    assert query(page=delayed, code=5)["error"]["retry_after"] == "30"
    query(page=cli.nzfetch.FetchError("timeout"), code=5)
    query(page=cli.nzfetch.Blocked("403"), code=4)
    limited = query(page=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
    assert limited["error"]["retry_after"] == "30"


def check_empty_listing():
    from contextlib import redirect_stdout
    from io import StringIO

    empty = (Path(__file__).parents[1] / "tests/fixtures/empty.html").read_text()
    panel = empty[empty.index('<div class='):empty.index('</html>')]
    args = ["search", "zzqpinezzq"]
    url = cli.page_url(args[1], 1)

    def reply(page, final=url):
        return page.encode(), "text/html", final

    replies = [reply(empty)]
    for flags in (["--json"], []):
        with (patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies),
              redirect_stdout(StringIO()) as out):
            assert cli.main(args + flags) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and "error" not in data
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
            assert "listed" in str(data["meta"]).lower()
        else:
            assert "listed" in out.getvalue().lower()
    for bad in (empty.replace("zzqpinezzq", "other"), empty.replace(panel, "<!--" + panel + "-->"),
                empty.replace("No products found", "Loading"), empty.replace("</html>", "unavailable</html>"),
                empty.replace("</html>", "<a rel='next'></a></html>"), empty + SEARCH):
        query(*args, page=bad, code=6)
    query(*args, page=reply(empty, cli.BASE + "/"), code=6)
    query(*args, page=reply(empty, cli.BASE + "/?post_type=product&s=zzqpinezzq"))
    query("search", "apple", page=reply(SEARCH, cli.URL), code=6)
    query("search", "apple", page=SEARCH.replace("?s=apple", "?s=other"), code=6)
    query("search", "apple", page=SEARCH.replace("</html>", panel + "</html>"))
    assert query("search", "braeburn", page=reply(PAGE, URL))["results"][0]["product_url"] == URL
    manuka = URL.replace("apple-braeburn", "manuka")
    product = PAGE.replace(URL, manuka).replace("Apple &#8216;Braeburn&#8217;", "Manuka")
    for spelling in ("Mānuka", "Ma\u0304nuka"):
        assert query("search", spelling, page=reply(product, manuka))["results"][0]["name"] == "Manuka"
    info = ('</div></div><div class="widget" data-widget_type="heading.default">'
            '<div class="elementor-widget-container"><div class="elementor-heading-title elementor-size-default">'
            'Dragon’s Tree</div></div></div><div class="product-growth"><ul>'
            '<li><label>Growth Rate:</label> <span>Medium</span></li>'
            '<li><label>Height after 5 years:</label> <span>2m</span></li>'
            '<li><label>Height when mature:</label> <span>5m</span></li></ul></div>')
    detailed = PAGE.replace("</h1>", "</h1>" + info)
    response = query(page=detailed)
    meta = response["meta"]
    with patch.object(cli, "lookup", return_value=response), redirect_stdout(StringIO()) as out:
        assert cli.main([]) == 0
    assert "Dragon’s Tree" in out.getvalue() and "Mature height 5m" in out.getvalue()
    assert meta["common_name"] == "Dragon’s Tree"
    assert meta["growth"] == dict(growth_rate="Medium", height_after_5_years="2m", mature_height="5m")
    assert not query(page=detailed.replace("product-growth", "other"))["meta"]["growth"]
    assert query("search", "Dragons–Tree", page=reply(detailed, URL))["results"][0]["common_name"] == "Dragon’s Tree"
    query("search", "‘’", code=2)
    assert cli.product_key("Mānuka–Dragon’s") == cli.product_key("manuka dragons")
    term = "Apple’s–Tree"
    listings = SEARCH.replace("for: apple", "for: Apples Tree").replace("?s=apple", "?s=Apple%E2%80%99s%E2%80%93Tree")
    assert query("search", term, page=listings)["meta"]["returned"] == 2
    query("search", "Kōwhai", page=reply(product, manuka), code=6)
    query("search", "Mánuka", page=reply(product, manuka), code=6)
    query("search", "braeburn", page=reply(PAGE, URL + "other/"), code=6)
    query("search", "banana", page=reply(PAGE, URL), code=6)
    tally = '<span class="prdctfltr_showing">Showing 1 - 2 of 3 results</span>'
    query("search", "apple", page=tally + SEARCH)
    # Three results at two per page cannot have a third page.
    phantom = '<a class="page-numbers" href="' + cli.page_url("apple", 3) + '">3</a>'
    query("search", "apple", page=tally + SEARCH.replace("</nav>", phantom + "</nav>"), code=6)
    # The second page must follow the first without repeating its last card.
    last = SEARCH.replace('aria-current="page" class="page-numbers current">1',
                          'aria-current="page" class="page-numbers current">2')
    last = re.sub(r'<a class="next page-numbers".*?</a>', "", last)
    last = last.replace("/page/2/", "/").replace(">2</a>", ">1</a>")
    overlap = tally.replace("1 - 2", "2 - 3") + last
    query("search", "apple", "--page", "2", page=reply(overlap, cli.page_url("apple", 2)), code=6)
    query("search", "apple", page=tally.replace("1 - 2", "1 - 3") + SEARCH, code=6)
    query("search", "braeburn", "--page", "2", page=reply(PAGE, URL), code=6)


if __name__ == "__main__":
    check_empty_listing()
    check()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
