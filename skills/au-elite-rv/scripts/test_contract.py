#!/usr/bin/env python3
"""Check cards and structured offers using invented vehicles in trimmed markup."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
CARD = (FIX / "card.html").read_text()
STOCK = (FIX / "stock.json").read_text()


def page(card=CARD, stock=STOCK, count=2):
    data = json.loads(stock)
    listing = data["@graph"][1]
    listing["numberOfItems"] = count
    for i in range(2, count + 1):
        replacement = str(100000+i)
        other = json.loads(STOCK.replace("100001", replacement))["@graph"][1]["itemListElement"][0]
        other["position"] = i
        listing["itemListElement"].append(other)
        card += CARD.replace("100001", replacement).replace("Exc. Gov. Charges", "Drive Away").replace(
            '<span class="ptag">Under offer</span>', "")
    return f"""<html><link rel="canonical" href="{cli.URL}">
<script type="application/ld+json">{json.dumps(data)}</script>
<h1>Used motorhomes for sale in Australia</h1>
<div class="vgrid" id="vgrid">{card}</div><p class="fnone">No vehicles match</p></html>"""


def run(code, *args, body=None, error=None):
    with patch.object(cli, "fetch", return_value=body if body is not None else page(), side_effect=error):
        data = cli.lookup(["--json", *args])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    return data


def fixtures():
    query = ("--model", "tourer")
    a, b = run(0, *query, "--location", "example")["results"]
    assert a["badge"] == "Under offer" and a["price_aud"] == 123000 and a["kilometres"] == 27000
    assert b["charge_terms"] == "Drive Away" and b["badge"] is None
    assert run(0, "--id", "100001")["results"] == [a]
    for classes in ("vcard featured", "featured vcard"):
        featured = page(CARD.replace('class="vcard"', f'class="{classes}"'))
        assert run(0, *query, body=featured)["results"] == [a, b]
    unbadged = CARD.replace('<span class="ptag">Under offer</span>', "")
    for changed in (unbadged.replace("</small></h2>", " · Under offer</small></h2>"),
                    unbadged.replace("Example feature", "Under&nbsp;offer"),
                    unbadged.replace("<a class", "<a data-offer class")):
        result = run(0, *query, body=page(changed))
        assert result["meta"]["partial"] and result["results"] == [b]
        run(6, "--id", "100001", body=page(changed))
    meta = run(0, *query, body=page(count=7))["meta"]
    assert meta["truncated"] and meta["returned"] == 5 and meta["matched"] == 7
    for args in ((), ("--id", "000"), ("--id", "unknown"), ("--location", "missing"),
                 ("--model", " "), ("--model", "unknown"), ("--page", "2")):
        run(2, *args)
    for old, new in (("27,000 km", "27,000 mi"), ("123,000", "23,000"), ("123,000", "123,000.50"),
                     ("Exc. Gov. Charges", ""), ("100001", "100000"), ("Tourer", "Bus"),
                     ("Under offer", "&#xFFFD;"), ("Under offer", "Sold"), ("QLD", "NSW"),
                     ('class="vcard"', 'class="vcard-old"'),
                     ("<a class", '<a style="visibility:collapse" class'),
                     ("<a class", "<a hidden class"), ("Diesel", "\ufffd"), ("ptag", "changed")):
        damaged = page(CARD.replace(old, new))
        result = run(0, *query, body=damaged)
        assert result["meta"]["partial"] and result["results"] == [b]
        assert result["meta"]["skipped_count"] == 1 and result["meta"]["skipped"][0]["position"] == 1
        run(6, "--id", "100001", body=damaged)
    for old, new in (("AUD", "USD"), ("KMT", "SMI"), ("123000", "0"), ("Tourer", "Car"), ("27000", "7000")):
        assert run(0, *query, body=page(stock=STOCK.replace(old, new)))["results"] == [b]
    for bad in ("", page()[:-10], page(card=""), page().replace("</html>", "Load more</html>"),
                page().replace("100002", "100001"), page().replace(CARD, "<!--" + CARD + "-->")):
        run(6, *query, body=bad)
    run(4, *query, error=cli.nzfetch.Blocked("403"))
    run(5, *query, error=cli.nzfetch.FetchError("timeout"))
    run(6, *query, error=cli.nzfetch.UnexpectedReply("HTTP 404"))
    assert run(4, *query, error=cli.nzfetch.RateLimited("429", retry_after="30"))["error"]["retry_after"] == "30"


def check_blank_features():
    for empty in ("", " ", "&nbsp;"):
        body = page(CARD.replace("Example feature", empty))
        row, = run(0, "--id", "100001", body=body)["results"]
        assert row["features"] is None


def check_damaged_duplicate():
    body = page(CARD.replace("27,000 km", "unknown"), count=3).replace("100002", "100001")
    result = run(0, "--model", "Tourer", body=body)
    assert [row["listing_id"] for row in result["results"]] == ["100003"]
    assert result["meta"]["skipped_count"] == 2
    run(6, "--id", "100001", body=body)


def check_showrooms():
    qld = page().replace("Example, QLD", "Burleigh Heads, QLD").replace('"Example"', '"Burleigh Heads"')
    for location in ("Burleigh Heads QLD", "“Būrleigh–Heads”,QLD", "Gold Coast", "QLD"):
        data = run(0, "--location", location, body=qld)
        assert data["meta"]["matched"] == 2
        assert data["results"][0]["features"] == "Example feature"
    vic = qld.replace("Burleigh Heads", "Lynbrook").replace("QLD", "VIC").replace("Motorhome", "Campervan")
    vic = vic.replace("<small>Example feature</small>", "", 1)
    rows = run(0, "--location", "Melbourne", "--body-type", "campervan", body=vic)["results"]
    assert rows[0]["location"] == "Lynbrook, VIC" and rows[0]["features"] is None
    assert len(run(0, "--body-type", "Motorhome", body=qld)["results"]) == 2
    run(2, "--location", "Gold Coast", body=vic)
    run(2, "--location", "Lynbrook QLD", body=vic)
    run(2, "--location", "Burleigh", body=qld)
    run(2, "--body-type", "motorhome", body=vic)
    run(2, "--body-type", "car", body=vic)
    bad = page(CARD.replace("27,000 km", "unknown"))
    meta = run(0, "--model", "Tourer", body=bad)["meta"]
    assert meta["skipped_count"] == 1 and meta["skipped"][0]["model"] == "Sample Tourer"
    assert meta["skipped"][0]["listing_id"] == "100001"
    duplicates = page(count=3).replace("100002", "100001")
    meta = run(0, "--model", "Tourer", body=duplicates)["meta"]
    assert meta["returned"] == 1 and [r["listing_id"] for r in meta["skipped"]] == ["100001", "100001"]


def check_empty():
    import io
    from contextlib import redirect_stdout

    import runpy
    import sys

    stock = json.loads(STOCK)
    stock["@graph"][1]["itemListElement"].clear()
    empty = page("", json.dumps(stock), 0)

    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.BASE + "/")):
        assert cli.lookup(["--model", "tourer"])["error"]["code"] == 6
    run(6, "--model", "tourer", body='<meta name="description" content="27 used motorhomes">' + empty)

    for text in ("14 vehicles in stock at this yard", "13 vehicles", "27 Used Motorhomes"):
        run(6, "--model", "tourer", body=empty.replace("</h1>", "</h1><p>" + text + "</p>"))
    run(6, "--model", "tourer", body=empty.replace("</html>", '<a class="featured vcard"></a></html>'))

    def invoke(args):
        with patch.object(sys, "argv", ["cli.py", *args]):
            try:
                runpy.run_path(cli.__file__, run_name="__main__")
            except SystemExit as exc:
                return exc.code
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.URL)):
            assert invoke(["--model", "tourer"] + flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "No used vehicles listed" in out.getvalue()
    for bad in (empty.replace("></div>", ">Unavailable</div>"), page(CARD, json.dumps(stock), 0),
                page().replace("vgrid", "renamed")):
        run(6, "--model", "tourer", body=bad)

if __name__ == "__main__":
    check_blank_features()
    check_damaged_duplicate()
    check_showrooms()
    check_empty()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    print(json.dumps(report))
