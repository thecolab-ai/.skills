#!/usr/bin/env python3
"""Check Art+Object archive dates, lot attribution, paging and prices offline."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
ARCHIVE = (FIX / "archive.html").read_text(encoding="utf-8")
CATALOGUE = (FIX / "catalogue.html").read_text(encoding="utf-8")
SALE = """<html><link rel="canonical" href="https://artandobject.co.nz/auctions/new-collectors-art-220">
<a href="https://artandobject.co.nz/catalogues/new-collectors-art-220" class="button bordered">View prices realised</a>
</html>"""
PAGE = ["--sale", "220", "--page", "2"]


def run(code, *opts, archive=ARCHIVE, sale=SALE, catalogue=CATALOGUE):
    with patch.object(cli, "fetch_reply", side_effect=[archive, sale, catalogue]):
        data = cli.lookup([*opts, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"].startswith(cli.BASE) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not data["results"]
    return data


def fixtures():
    archive = ARCHIVE.split("</h1>")[0] + "</h1></html>"
    run(6, archive=archive.replace("Auction Archive", "Other"))
    run(6, archive=archive)
    hidden = ARCHIVE.replace("</h1>", "</h1><!--").replace("</html>", "--></html>")
    run(6, archive=hidden)
    run(6, *PAGE, archive=archive)
    blank = CATALOGUE.split('<div class="col-sm-6')[0].replace("/p2", "") + "Showing page 1 of 1 pages</html>"
    run(6, "--sale", "220", catalogue=blank)
    run(6, "--sale", "220", catalogue=blank.replace("(30)", "(0)").replace("</html>", "Unavailable</html>"))
    run(6, "--sale", "220", catalogue=blank.replace("(30)", "(0)"))
    for final, code in ((cli.ARCHIVE + "/", 0), (cli.BASE + "/", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(ARCHIVE.encode(), "text/html", final)):
            assert cli.lookup([]).get("error", {}).get("code", 0) == code
    results = run(0, "--year", "2026")
    first, second = results["results"]
    assert first["sale_date"] == "2026-12-10" and second["sale"] == "213"
    assert run(0, "--query", "Ceramics")["results"] == [second]
    for args in (("--year", "1900"), ("--sale", "900"), ("--query", "xxx"), ("--query", " "),
                 ("--page", "1"), ("--sale", "220", "--year", "2005"), ("--sale", "../")):
        run(2, *args)
    result = run(0, *PAGE)
    a, b = result["results"]
    assert a["price_label"] == "Price Realised" and a["price_display"] == "$1,706"
    assert b["lot"] == "27.1" and b["artist"] is None and b["price_label"] == "Estimated Price"
    assert b["price_display"] == "$3000 - $5000" and result["meta"]["total"] == 30
    assert result["meta"]["next_page"] is None and not result["meta"]["paging_complete"]
    run(6, "--sale", "220")
    for old, new in (("Showing page 2", "Showing page 1"), ("(30)", "(31)"), ("Thursday", "Friday"),
                     ("10th", "17th"), ("new-collectors-art-220", "other"), ("</html>", "")):
        run(6, *PAGE, catalogue=CATALOGUE.replace(old, new))
    for old, new in (("$1,706", "$170,6"), ("Price Realised", "Bid"), ("Example", "�"),
                     ("Sample One", "Sample &#xFFFD;"), ("example-one", "other"),
                     ("$1,706", "<del>$1,706</del>")):
        partial = run(0, *PAGE, catalogue=CATALOGUE.replace(old, new, 1))
        assert partial["results"] == [b] and partial["meta"]["skipped"][0]["lot"] == "27"
    unknown = CATALOGUE.replace("$3000 - $5000", "$ - $")
    result = run(0, *PAGE, catalogue=unknown)
    assert result["results"][1]["price_display"] is None and result["meta"]["missing_prices"] == 1
    undisclosed = CATALOGUE.replace(' <h6 class="senary-heading">Estimated Price</h6>\n<p>$3000 - $5000</p> ',
                                    "Sold for an undisclosed amount")
    item = run(0, *PAGE, catalogue=undisclosed)["results"][1]
    assert item["price_display"] is None and item["price_label"] == "Sold for an undisclosed amount"
    offered = undisclosed.replace("Sold for an undisclosed amount", "Currently under offer")
    result = run(0, *PAGE, catalogue=offered)
    assert result["meta"]["partial"] and result["meta"]["missing_prices"] == 1
    assert result["meta"]["skipped_count"] == 0
    assert result["results"][1] == dict(b, price_label="Currently under offer", price_display=None)
    run(6, *PAGE, catalogue=CATALOGUE.replace("27.1", "27"))
    run(6, *PAGE, sale=SALE.replace("View prices realised", "Register"))
    run(6, archive=ARCHIVE.replace("slide swiper-slide", "other", 1))
    result = run(0, archive=ARCHIVE.replace("24th February", "31st February"))
    assert result["results"] == [first] and result["meta"]["partial"]
    run(6, archive="")
    run(4, archive=cli.nzfetch.Blocked("403"))
    run(5, *PAGE, sale=cli.nzfetch.FetchError("timeout"))
    assert run(4, *PAGE, catalogue=cli.nzfetch.RateLimited("429", retry_after="10"))["error"]["retry_after"] == "10"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    print(json.dumps(report))
