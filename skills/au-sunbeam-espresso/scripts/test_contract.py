#!/usr/bin/env python3
"""Offline coverage, price, identity and measurement checks."""
import io
from contextlib import redirect_stdout
from unittest.mock import patch
import json
import sys

import cli
from smoke_test import ROOT, FIRST, LAST, PRODUCT, fixtures, invoke
from contract_test import audit_skill


def checks():
    fixtures()
    extra = ("<tr><th>Cord Length</th><td>720mm</td></tr>"
             "<tr><th>Group Head</th><td>58mm Commercial Size</td></tr>"
             "<tr><th>Heating System</th><td>Dual Thermoblock</td></tr>"
             "<tr><th>Pump Pressure</th><td>15 Bar</td></tr>"
             "<tr><th>Capacity / Size</th><td>1.5L</td></tr>")
    page = PRODUCT.replace("</tbody>", extra + "</tbody>", 1)
    doc = invoke(" “ēap—8500 bk” ", pages=[FIRST, LAST, page])
    specs = doc["results"][0]["specifications"]
    assert specs["Cord Length"] == "720mm" and specs["Group Head"] == "58mm Commercial Size"
    assert specs["Heating System"] == "Dual Thermoblock" and specs["Pump Pressure"] == "15 Bar"
    assert specs["Capacity / Size"] == "1.5L" and specs["Water Tank"] == "1.8L"
    doc = invoke("EAP8500BK", pages=[FIRST, LAST, page.replace("15 Bar", "15")])
    assert doc["meta"]["unknown_fields"] == ["Pump Pressure"]
    doc = invoke(pages=[FIRST.replace("product-item-link", "broken-link"), LAST])
    assert doc["meta"]["skipped_models"] == ["EMP2000BK"] and doc["meta"]["skipped_count"] == 1
    assert [r["model"] for r in doc["results"]] == ["EAP8500BK"]
    assert invoke(pages=[FIRST.replace("product-item-sku", "broken"), LAST])["meta"]["skipped_models"] == ["position 1"]
    for token in ("product-item-sku", "product-item-link"):
        line, = [line for line in FIRST.splitlines() if token in line]
        hidden = FIRST.replace(line, f"<!--{line}-->")
        doc = invoke(pages=[hidden, LAST])
        assert doc["meta"]["skipped_positions"] == [1], token
        assert [r["model"] for r in doc["results"]] == ["EAP8500BK"]
        stale = FIRST.replace(line, f"<!--{line}-->{line}")
        assert invoke(pages=[stale, LAST])["meta"]["returned"] == 2
    for model in ("", "NOPE", "../unknown", "--help-me"):
        invoke(model, expected=2)
    for first in ("", FIRST[:-8], FIRST.replace('rel="next"', 'rel="other"')):
        invoke(pages=[first], expected=6)
    labelled = FIRST.replace("</h2>", '</h2><span class="od-productlabel-text">'
                             '<strong>Coming Soon</strong></span>')
    assert invoke(pages=[labelled, LAST])["results"][0]["labels"] == ["Coming Soon"]
    for first in (FIRST.replace("<li ", "<li hidden "), FIRST.replace("<li ", "<!--<li ").replace("</li>", "</li>-->"),
                  FIRST.replace("<li ", "<div hidden><li ").replace("</li>", "</li></div>")):
        doc = invoke(pages=[first, LAST])
        assert doc["meta"]["skipped_positions"] == [1] and doc["meta"]["partial"]
        assert [r["model"] for r in doc["results"]] == ["EAP8500BK"]
    for first in (labelled.replace("Coming Soon", "Coming &#xfffd;oon"),
                  FIRST.replace("179.00", "109.00"), FIRST.replace("179.00", "<s>179.00</s>"),
                  FIRST.replace("EMP2000BK", "OTHER", 2)):
        m = invoke(pages=[first, LAST])["meta"]
        assert m["partial"] and m["skipped_positions"] == [1] and m["returned"] == 1
        invoke("EMP2000BK", pages=[first, LAST], expected=6)
    invoke(pages=[FIRST.replace("EMP2000BK", "EAP8500BK"), LAST], expected=6)
    for second in (FIRST, LAST[:-8], LAST.replace("2</span>", "1</span>", 1), cli.nzfetch.FetchError("503")):
        m = invoke(pages=[FIRST, second])["meta"]
        assert m["partial"] and not m["paging_complete"] and m["unread_count"] == 1
    tank = "<tr><th>Water Tank</th><td>1.8L</td></tr>"
    withdrawn = PRODUCT.replace(tank, f"<!--{tank}-->")
    doc = invoke("EAP8500BK", pages=[FIRST, LAST, withdrawn])
    assert doc["meta"]["partial"] and doc["meta"]["unknown_fields"] == ["Water Tank"]
    assert doc["results"][0]["specifications"]["Wattage"] == "1235 - 1470W"
    wrapper = '<div class="product-preferences-wrapper">'
    trigger = '<a data-toggle="trigger" href="#specifications">Specifications</a>'
    tab = ('<div id="specifications" class="description-tabs__content specifications" '
           'data-role="content" style="display: none;">')
    tabbed = PRODUCT.replace(wrapper, trigger + tab + wrapper, 1).replace("</table></div>", "</table></div></div>", 1)
    assert not invoke("EAP8500BK", pages=[FIRST, LAST, tabbed])["meta"]["partial"]
    invoke("EAP8500BK", pages=[FIRST, LAST, tabbed.replace(trigger, "")], expected=6)
    for attr in ("hidden", 'style="display:none"', 'aria-hidden="true"', 'style="visibility:hidden"'):
        hidden = tabbed.replace(wrapper, f"<div {attr}>" + wrapper, 1).replace("</table></div>", "</table></div></div>", 1)
        invoke("EAP8500BK", pages=[FIRST, LAST, hidden], expected=6)
        first, second = tabbed.rsplit("<table>", 1)
        doc = invoke("EAP8500BK", pages=[FIRST, LAST, first + f"<table {attr}>" + second])
        assert doc["meta"]["partial"] and doc["meta"]["unknown_fields"] == ["Net / Gross Weight"]
        assert doc["results"][0]["specifications"]["Water Tank"] == "1.8L"
    price, = [line for line in PRODUCT.splitlines() if 'data-price-amount=' in line]
    for product in (PRODUCT.replace(price, f"<!--{price}-->"), PRODUCT.replace("1099", "1098"), PRODUCT.replace("EAP8500BK", "OTHER", 1),
                    PRODUCT.replace("AUD", "USD"), PRODUCT.replace("1.8L", "<del>1.8L</del>"), PRODUCT[:-8]):
        invoke("EAP8500BK", pages=[FIRST, LAST, product], expected=6)
    for old, new, field in (("Water Tank", "Tank", "Water Tank"), ("360 x", "350 x", "Dimensions"),
                            ("W</td>", "kW</td>", "Wattage")):
        doc = invoke("EAP8500BK", pages=[FIRST, LAST, PRODUCT.replace(old, new, 1)])
        assert doc["meta"]["partial"] and doc["meta"]["unknown_fields"] == [field]
        assert doc["results"][0]["specifications"][field] is None
    invoke(pages=[cli.nzfetch.Blocked("403")], expected=4)
    invoke("EAP8500BK", pages=[FIRST, LAST, cli.nzfetch.FetchError("timeout")], expected=5)
    limited = invoke(pages=[FIRST, cli.nzfetch.RateLimited("429", retry_after="30")])
    assert limited["meta"]["partial"] and limited["meta"]["retry_after"] == "30"


def check_empty():
    import re
    page = re.sub(r'<link rel="next"[^>]+>', "", FIRST)
    page = re.sub(r'(<span class="toolbar-number">)\d+', r"\g<1>0", page)
    blank = re.sub(r"<li .*?</li>", "", page, flags=re.S)
    # The live out-of-range page supplies the message. Only a first page can confirm an empty category.
    past = (ROOT / "tests/fixtures/empty.html").read_text()
    empty = past.replace("?p=8", "")
    invoke(pages=[empty.replace("<link ", "<!--<link ").replace("<h1 ", "--><h1 ")], expected=6)
    for bad in (past, blank, empty.replace("matching", "loading"), empty.replace("<main ", "<main hidden "),
                empty.replace("</main>", "<a rel='next'>Next</a></main>")):
        invoke(pages=[bad], expected=6)
    for flags in (["--json"], []):
        with patch.object(cli, "fetch", return_value=empty), redirect_stdout(io.StringIO()) as out:
            assert cli.main(flags) == 0, out.getvalue()
        assert "No espresso models listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["total"] == 0
    assert invoke(pages=[FIRST, past.replace("?p=8", "?p=2")])["meta"]["page_error"]
    invoke(pages=[page], expected=6)
    invoke(pages=[blank.replace("</html>", "<a rel='next'>Next</a></html>")], expected=6)


def check_redirects():
    first = (FIRST.encode(), "text/html", cli.URL + "/")
    for final, complete in ((cli.URL + "/?p=2", True), (cli.URL, False)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[first, (LAST.encode(), "text/html", final)]):
            data = cli.lookup([])
        assert data["meta"]["paging_complete"] == complete
        if not complete:
            assert "Redirect" in data["meta"]["page_error"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(FIRST.encode(), "text/html", cli.ROOT)):
        assert cli.lookup([])["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    check_empty()
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
