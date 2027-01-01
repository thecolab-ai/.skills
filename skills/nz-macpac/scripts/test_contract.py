#!/usr/bin/env python3
"""Offline offer, navigation and partial result checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, fixtures
from contract_test import audit_skill


def run(page, code=0, number=1):
    output = StringIO()
    url = cli.SEARCH + f"?q=tent&start={(number-1)*cli.SIZE}&sz={cli.SIZE}"
    with patch.object(cli, "fetch", side_effect=[(page, url)]), redirect_stdout(output):
        assert cli.main(["tent", "--page", str(number), "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"].startswith(cli.SEARCH)
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def checks():
    fixtures()
    for term, path in (("down jacket", "/puffer-jackets"), ("puffer", "/puffer-jackets"),
                       ("puffer jacket", "/puffer-jackets"), ("puffers", "/puffer-jackets"),
                       ("backpacks", "/backpacks-range?search_term=backpack"),
                       ("sleeping bags", "/sleeping-bags?search_term=sleeping%20bag")):
        with patch.object(cli, "fetch", return_value=(PAGE, cli.BASE + path)):
            result = cli.lookup([term])
            assert result["results"] and result["meta"]["query"] == term, result
            assert "category" in result["meta"]["note"]
    for old, new in (("NZ$1,099.00", ""), ("Members", ""), ("price-sales club-price", "price-sales"),
                     ("NZ$1,099.00", "AU$1,099.00"), ("100111.html", "100112.html"),
                     ("NZ$1,099.00", "<del>NZ$1,099.00</del>"), ("price-value", "price-value hidden"),
                     ("NZ$1,099.00", "<!--NZ$1,099.00-->"), ("product-tile\"", 'product-tile" hidden')):
        result = run(PAGE.replace(old, new, 1))
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
        assert result["results"][0]["name"] == "Sample Pack"
    assert run(PAGE.replace("2 Products", "3 Products"))["meta"]["skipped_count"] == 1
    run(PAGE.replace("100222-CLEARANCE", "100111"), 6)
    run(PAGE.replace("Products", "Items"), 6)
    run(PAGE[:-10], 6)
    run("<html>We're sorry, no results were found for your search:</html>", 6)
    run(PAGE, 2, 0)
    run(PAGE, 2, 2)
    with patch.object(cli, "SIZE", 2):
        first = PAGE.replace("2 Products", '4 Products').replace("</html>",
            '<li class="current-page">1</li><a class="page-next">Next</a></html>')
        assert run(first)["meta"]["next_page"] == 2
        run(first.replace("page-next", "none"), 6)
        second = first.replace(">1</li>", ">2</li>").replace("page-next", "none")
        target = cli.BASE + "/tents"
        with patch.object(cli, "fetch", side_effect=[(first, target + "?search_term=tent"),
                                                    (second, target + "?search_term=tent&start=2&sz=2")]) as fetch:
            result = cli.lookup(["tent", "--page", "2"])
            assert fetch.call_args.args == (target + "?search_term=tent&start=2&sz=2",)
            assert result["meta"]["paging_complete"] and result["meta"]["next_page"] is None
        puffers = cli.BASE + "/puffer-jackets"
        with patch.object(cli, "fetch", side_effect=[(first, puffers), (second, puffers + "?start=2&sz=2")]) as fetch:
            assert cli.lookup(["Down Jackets", "--page", "2"])["meta"]["page"] == 2
            assert fetch.call_args.args == (puffers + "?start=2&sz=2",)
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="30"), 4)):
        with patch.object(cli, "fetch", side_effect=exc):
            error = cli.lookup(["tent"])["error"]
            assert error["code"] == code
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert error["retry_after"] == "30"


def check_empty():
    panel = (ROOT / "tests/fixtures/empty.html").read_text()
    with patch.object(cli, "fetch", return_value=(panel, cli.SEARCH + "?q=zzqxvzxq&start=0&sz=12")):
        result = cli.lookup(["zzqxvzxq"])
        assert result["results"] == [] and "None listed" in result["meta"]["note"]
    empty = panel.replace("zzqxvzxq", "tent")
    with patch.object(cli, "fetch", return_value=(empty, cli.SEARCH + "?q=tent")):
        assert cli.lookup(["tent"])["error"]["code"] == 6
    # A missing size cannot make page two valid on a verified zero-hit search.
    with patch.object(cli, "fetch", return_value=(empty, cli.SEARCH + "?q=tent&start=12")):
        assert cli.lookup(["tent", "--page", "2"])["error"]["code"] == 2
    with patch.object(cli, "fetch", return_value=(panel, cli.SEARCH + "?q=tent&start=12")):
        assert cli.lookup(["tent", "--page", "2"])["error"]["code"] == 6
    for bad in (panel, empty.replace("</html>", "<a rel='next'></a></html>"),
                "<script>" + empty + "</script>", empty + PAGE,
                PAGE.split('<div class="product-tile"')[0].replace("2 Products", "0 Products") + "</html>"):
        run(bad, 6)
    run(empty, 2, 2)
    run(empty.replace("</html>", "<a rel = next>Next</a></html>"), 6)
    run("<template>" + empty + "</template>", 6)
    for page in (PAGE, empty):
        for target in ("/", "/puffer-jackets", "/search/go?q=coat", "/search/go?q=tent&q=coat", "/search/go?q=tent&start=12",
                       "/search/go?q=tent&sz=24", "/tents?search_term=coat", "/maintenance?q=tent"):
            with patch.object(cli, "fetch", return_value=(page, cli.BASE + target)):
                assert cli.lookup(["tent"])["error"]["code"] == 6
    with patch.object(cli, "fetch", return_value=(empty.replace("tent", "puffer"), cli.BASE + "/puffer-jackets")):
        assert cli.lookup(["puffer"])["error"]["code"] == 6
    with patch.object(cli, "fetch", return_value=(PAGE, cli.BASE + "/coats?search_term=backpack")):
        assert cli.lookup(["backpacks"])["error"]["code"] == 6
    with patch.object(cli, "fetch", return_value=(PAGE, cli.BASE + "/clearance?search_term=clearance")):
        assert cli.lookup(["Clearance"])["results"]
    with patch.object(cli, "fetch", side_effect=[(PAGE, cli.BASE + "/tents?search_term=tent"),
                                                (PAGE, cli.BASE + "/tents?start=12&sz=12")]):
        assert cli.lookup(["tent", "--page", "2"])["error"]["code"] == 6


def check_search_and_prices():
    raw = PAGE.encode().replace(b"Sample Tent", b"Sample \xff")
    url = cli.SEARCH + "?q=tent&start=0&sz=12"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "text/html", url)):
        data = cli.lookup(["tent"])
        assert data["meta"]["skipped"] == ["card 1 (item 100111)"] and data["meta"]["returned"] == 1
    first, last = run(PAGE)["results"]
    damaged = run(PAGE.replace("test-tent/", "t\ufffdst-tent/"))
    assert damaged["meta"]["partial"] and damaged["results"] == [last]
    assert first["standard_price"] == "NZ$1,499.00" and first["was_price"] is None
    assert last["standard_price"] == "NZ$79.99" and last["was_price"] == "NZ$45.00"
    for bad in ("AU$45.00", "<del>NZ$45.00</del>", "NZ$45.00</span><span class=\"price-was\">NZ$46.00"):
        row = run(PAGE.replace("NZ$45.00", bad))["results"][1]
        assert row["was_price"] is None and row["displayed_price"] == last["displayed_price"]
    out = StringIO()
    with patch.object(cli, "fetch", return_value=(PAGE, cli.SEARCH + "?q=tent")), redirect_stdout(out):
        assert cli.main(["tent"]) == 0
    assert "Now NZ$29.00 - NZ$37.00 • Standard NZ$79.99 • Was NZ$45.00" in out.getvalue()
    for bad in (PAGE.replace(" tent</span>", " boots</span>"), PAGE.replace("res-text", "missing"),
                "<template>" + PAGE + "</template>", PAGE.replace(" tent</span>", " </span>")):
        run(bad, 6)
    correction = ' - Showing results for &quot;<a><span itemprop="name"> tents</span></a>&quot;'
    page = PAGE.replace("</a>&quot;", "</a>&quot;" + correction)
    m = run(page)["meta"]
    assert m["query"] == "tent" and m["corrected_query"] == "tents" and '"tents"' in m["note"]
    run(page.replace(" tents</span>", "  </span>"), 6)
    run(page.replace(" tents</span>", " t\ufffdnts</span>"), 6)
    run(page.replace("Showing results for", "Something else"), 6)
    quoted = PAGE.replace(" tent</span>", " &quot;tent&quot;</span>")
    with patch.object(cli, "fetch", return_value=(quoted, cli.SEARCH + "?q=%22tent%22")):
        assert cli.lookup(['"tent"'])["meta"]["corrected_query"] is None
    page = PAGE.replace(" tent</span>", " Women&rsquo;s rAīn–jacket</span>")
    with patch.object(cli, "fetch", return_value=(page, cli.SEARCH + "?q=womens+rain+jacket")):
        assert cli.lookup(["womens rain jacket"])["results"]
        assert cli.lookup([" ’ — "])["error"]["code"] == 2


if __name__ == "__main__":
    check_search_and_prices()
    check_empty()
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
