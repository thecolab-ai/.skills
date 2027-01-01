#!/usr/bin/env python3
"""Check listing coverage, dates, stock matching, odometer and prices."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import re
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
VEHICLE = (FIX / "vehicle.html").read_text(encoding="utf-8")
MAP = (FIX / "listings.xml").read_text(encoding="utf-8")
STAMP = cli.datetime.now(cli.timezone.utc).isoformat()
INDEX = f"""<sitemapindex {MAP.splitlines()[0].split(" ", 1)[1]}
<sitemap><loc>{cli.LIST}</loc><lastmod>{STAMP}</lastmod></sitemap>
</sitemapindex>"""


def run(code, *opts, index=INDEX, listings=MAP, detail=VEHICLE):
    with patch.object(cli, "fetch", side_effect=[index, listings, detail]), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([*opts, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.BASE) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    p = run(0)
    a, b = p["results"]
    assert a["stock"] == "NL123" and "2.0 sport" in a["index_terms"] and "price_nzd" not in a
    assert b["page_modified"].endswith("+13:00") and p["meta"]["total"] == 2
    assert run(0, "--branch", "New Lynn", "--query", "2020 model a")["results"] == [a]
    models = MAP.replace("example/model-a", "mazda/cx-5").replace("example/model-b/2021", "mazda/cx-9/2015")
    for query in ("Mazda CX5", "CX 5 mazda", "Māzda ‘CX‑5’", "CX–5 2020"):
        match, = run(0, "--query", query, listings=models)["results"]
        assert match["stock"] == "NL123"
    run(2, "--query", "CX-5", "--branch", "Gisborne", listings=models)
    run(2, "--query", "CX-2", listings=models)
    # The dealer can put SX4 in the trim of an S-Cross, and vice versa.
    trims = MAP.replace("example/model-a/2020/2.0+sport", "suzuki/s-cross/2016/sx4+good+look")
    trims = trims.replace("example/model-b/2021", "suzuki/sx4/2015/s+cross")
    for query in ("Suzuki SX4", "Suzuki S-Cross"):
        assert run(0, "--query", query, listings=trims)["meta"]["matched"] == 1
        broad = run(0, "--query", query, "--keywords-only", listings=trims)
        assert broad["meta"]["matched"] == 2
    run(2, "--keywords-only")
    run(2, "--keywords-only", "--stock", "NL123")
    numeric = models.replace("/cx-5/", "/3/").replace("/2015/", "/2013/")
    assert run(0, "--query", "Mazda 3", listings=numeric)["meta"]["matched"] == 1
    run(2, "--query", "Mazda 2", listings=numeric)
    assert run(0, "--query", "Mazda 2020", listings=numeric)["meta"]["matched"] == 1
    assert run(0, "--query", "2013", listings=numeric)["results"][0]["stock"] == "GS456"
    for query in ("XTrail", "X‑Trail", "X Trail"):
        assert run(0, "--query", query, listings=models.replace("cx-5", "x-trail"))["meta"]["matched"] == 1
    assert run(0, "--limit", "1")["meta"]["truncated"]
    stock = ("--stock", "nl123")
    row, = run(0, *stock)["results"]
    assert row["price_nzd"] == 15000 and row["on_road_costs"] == "+ORC" and row["kilometres"] == 90001
    assert all(row[field] is None for field in ("seats", "body_type", "colour", "fuel", "transmission"))
    specs = ('<table class="table table-specs">'
             '<tr> <td><strong>Fuel</strong></td> <td><a href="/vehicles">Hybrid</a></td> </tr>'
             '<tr> <td><strong>Colour</strong></td> <td>Black &amp; white</td> </tr>'
             '<tr> <td><strong>Type</strong></td> <td>RV/SUV</td> </tr>'
             '<tr> <td><strong>Transmission</strong></td> <td>Automatic</td> </tr>'
             '<tr> <td><strong>Seats</strong></td> <td>7</td> </tr></table>')
    vehicle = VEHICLE.replace("</h1>", "  </h1>").replace("</html>", 2 * specs + "</html>")
    enriched, = run(0, *stock, detail=vehicle)["results"]
    assert enriched["fuel"] == "Hybrid" and enriched["transmission"] == "Automatic"
    assert enriched["colour"] == "Black & white" and enriched["body_type"] == "RV/SUV"
    assert enriched["seats"] == 7 and enriched["name"] == "2020 Example Model A"
    compact = vehicle.replace(specs, specs.replace("> <", "><")).replace("</html>", "<!--" + specs.replace("Hybrid", "Diesel") + "--></html>")
    assert run(0, *stock, detail=compact)["results"][0]["fuel"] == "Hybrid"
    conflict = vehicle.replace("Hybrid", "Diesel", 1).replace(">7<", ">TBC<")
    uncertain, = run(0, *stock, detail=conflict)["results"]
    assert uncertain["fuel"] is None and uncertain["seats"] is None and uncertain["price_nzd"] == 15000
    for damaged in ("<span>Diesel</span>", "&#xfffd;", ""):
        mixed = vehicle.replace("Hybrid", damaged, 1)
        record, = run(0, *stock, detail=mixed)["results"]
        assert record["fuel"] is None and record["seats"] == 7
    with patch.object(cli, "fetch", side_effect=[INDEX, MAP, vehicle]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(stock) == 0
    assert "RV/SUV | Hybrid | Automatic | Black & white | 7 seats" in out.getvalue()
    desc = ('<div id="collapse-desc" class="accordion-collapse collapse"><div class="panel-body">'
            '<p>Illustration<br /> $595 on-road costs apply.<br /> </p></div></div>'
            '<div>ORC $999</div>')
    text_only = VEHICLE.replace('<small class="orcincluded">+ORC</small>', '').replace('</html>', desc + '</html>')
    priced, = run(0, *stock, detail=text_only)["results"]
    assert priced["on_road_costs"] == "$595 on-road costs apply." and priced["price_nzd"] == 15000
    charge = "$595 on-road costs apply."
    for start, end in (("<del>", "</del>"), ("<span hidden>", "</span>"), ("<s>", "</s>"),
                       ('<div style="display:none">', "</div>"), ("<strike>", "</strike>")):
        hidden = text_only.replace(charge, start + charge + end)
        uncertain, = run(0, *stock, detail=hidden)["results"]
        assert "unknown" in uncertain["on_road_costs"] and "595" not in str(uncertain["description_costs"])
    nested = text_only.replace(charge, "<div>Other terms</div>" + charge)
    assert run(0, *stock, detail=nested)["results"] == [priced]
    for broken in (text_only.replace("</div></div>", "</div>"), text_only.replace("panel-body", "changed"),
                   text_only.replace(charge, "ORC $995<br>" + charge)):
        uncertain, = run(0, *stock, detail=broken)["results"]
        assert "unknown" in uncertain["on_road_costs"] and "595" not in str(uncertain["description_costs"])
    both = VEHICLE.replace("</html>", desc.replace("$595 on-road costs apply.", "ORC $595") + "</html>")
    with_badge, = run(0, *stock, detail=both)["results"]
    assert with_badge["on_road_costs"] == "+ORC" and with_badge["description_costs"] == ["ORC $595"]
    zero = re.sub("<script.*?</script>", "", VEHICLE).replace("15000", "0").replace("15,000", "0")
    assert run(0, *stock, detail=zero)["results"][0]["price_nzd"] is None
    for old, new in (("15,000", "1,500"), ("NZD", "AUD"), ("90,001 Kms", "90,001 miles"),
                     ("NL123", "NL321"), ("nl123.html", "other.html"), ("Model", "&#xFFFD;")):
        run(6, *stock, detail=VEHICLE.replace(old, new, 1))
    for args in (("--branch", "Unknown"), ("--query", "van"), ("--query", "--"),
                 ("--limit", "0"), ("--stock", "XYZ"), ("--stock", "MN001")):
        run(2, *args)
    duplicate = MAP.replace("</urlset>", MAP[MAP.index("<url>"):MAP.index("</url>") + 6] + "</urlset>")
    partial = run(0, listings=duplicate)
    assert partial["results"] == [b] and partial["meta"]["skipped_count"] == 2
    run(6, *stock, listings=duplicate)
    for old, new in (("2026-01-11", "invalid"), ("/usedcar/", "/other/"), ("example", "�")):
        p = run(0, listings=MAP.replace(old, new, 1))
        assert p["results"] == [b] and p["meta"]["partial"]
    assert run(0, listings=MAP.replace("/usedcar/", "/other/", 1))["meta"]["skipped"][0]["stock"] == "NL123"
    run(6, listings=MAP[:-12])
    old = run(0, index=INDEX.replace(STAMP, "2001-01-01T10:00:00Z"))
    assert "seven days old" in old["meta"]["notice"]
    assert run(0, "--branch", "Nēw–Lynn")["results"] == [a]
    run(6, index=INDEX.replace("</sitemapindex>", INDEX[INDEX.index("<sitemap>"):]))
    run(4, index=cli.nzfetch.Blocked("403"))
    run(5, listings=cli.nzfetch.FetchError("timeout"))
    assert run(4, *stock, detail=cli.nzfetch.RateLimited("429", retry_after="20"))["error"]["retry_after"] == "20"



# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    empty = re.sub("<url>.*?</url>", "", MAP, flags=re.S)
    run(6, listings=empty)
    run(6, listings="")
    for bad in (MAP.replace("<url>", "<item>").replace("</url>", "</item>"),
                empty.replace("</urlset>", "Unavailable</urlset>"), empty[:-10]):
        run(6, listings=bad)
    run(6, "--branch", "New Lynn", listings=MAP.replace("/usedcar/", "/other/", 1))


def check_redirects():
    for final, code in ((cli.LIST + "/", 0), (cli.ROOT, 6)):
        replies = [(INDEX.encode(), "application/xml", cli.ROOT), (MAP.encode(), "application/xml", final)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            assert cli.lookup([]).get("error", {}).get("code", 0) == code

    listed = re.search(r"<loc>([^<]+)</loc>", MAP)[1]
    alias = listed.replace("/usedcar/", "/used-cars/")
    for final, code in ((alias, 0), (alias.replace("nl123", "nl124"), 6),
                        (alias.replace("new-lynn", "gisborne"), 6), (alias + "?other=1", 6)):
        replies = [(INDEX.encode(), "application/xml", cli.ROOT), (MAP.encode(), "application/xml", cli.LIST),
                   (VEHICLE.encode(), "text/html", final)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            doc = cli.lookup(["--stock", "NL123"])
        assert doc.get("error", {}).get("code", 0) == code
        if not code:
            assert doc["results"][0]["price_nzd"] == 15000


if __name__ == "__main__":
    check_redirects()
    check_empty()
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    print(json.dumps(report))
