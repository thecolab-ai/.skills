#!/usr/bin/env python3
"""Check campaign boundaries, two claim clocks and damaged Festool listings."""
from datetime import date
from contextlib import redirect_stdout
import io
import json
import sys

from unittest.mock import patch

import cli
from smoke_test import ROOT, PAGE, TERMS, fixtures, invoke
from contract_test import audit_skill


def checks():
    fixtures()
    for rel in ("nofollow next", "prev"):
        paged = PAGE.replace("</html>", f'<link rel="{rel}" href="?page=2"></html>')
        invoke(pages=[paged, TERMS], expected=6)
    for arg in ("", "sku", "999999", "../", "--page"):
        invoke(arg, expected=2)
    for page in ("", PAGE[:-8], PAGE.replace("3</span>", "4</span>"),
                 PAGE.replace("<html>", "<html><a rel='next'>Next</a>"),
                 PAGE.replace("30 days", "12 days", 1), PAGE.replace("GST inclusive", "ex GST"),
                 PAGE.replace("31/12", "30/09"), PAGE.replace("Buy ", "Buy <del>")):
        invoke(pages=[page, TERMS], expected=6)
    for terms in ("", TERMS.replace("14 days", "21 days"), TERMS.replace("14 days", "<s>14 days</s>")):
        invoke(pages=[PAGE, terms], expected=6)
    for target, start in ((PAGE, '<p class="ft-seg-terms">'), (PAGE, '<p class="ft-seg-offer-h">'),
                          (TERMS, "<p>Redemption Period:")):
        a = target.index(start)
        b = target.index("</p>", a) + 4
        for wrap in ("<!--{}-->", "<div hidden>{}</div>", "<template>{}</template>"):
            withdrawn = target[:a] + wrap.format(target[a:b]) + target[b:]
            pages = (PAGE, withdrawn) if target == TERMS else (withdrawn, TERMS)
            invoke(pages=pages, expected=6)
    assert cli.campaign(PAGE, TERMS, date(2027, 1, 1))["stale"]
    assert not cli.campaign(PAGE, TERMS, date(2026, 12, 31))["stale"]
    assert cli.campaign(PAGE, TERMS, date(2026, 9, 30))["future"]
    for before, after in (("$430.00", "$430.01"), ("Item No. 576882", "Code 1"),
                          ("<li ", "<li hidden "), ("$430.00", "<del>$430.00</del>"),
                          ("backorder", "in-stock"), ("576882.html", "576880.html"),
                          ('class="product-item-info"', 'class="other"')):
        page = PAGE.replace(before, after, 1)
        m = invoke(pages=[page, TERMS])["meta"]
        assert m["partial"] and m["skipped_positions"] == [1] and m["returned"] == 2
        assert m["skipped_names"] == [invoke()["results"][0]["name"]]
        invoke("576882", pages=[page, TERMS], expected=6)
    missing = PAGE.replace("product-item-link", "unknown", 1)
    assert invoke(pages=[missing, TERMS])["meta"]["skipped_names"] == ["576882"]
    with patch.object(cli, "fetch", side_effect=[missing, TERMS]), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped 1" in out.getvalue() and "1 576882" in out.getvalue()
    duplicate = PAGE.replace("578297", "576882").replace("$430.00", "?")
    assert invoke(pages=[duplicate, TERMS])["meta"]["skipped_positions"] == [1, 2]
    assert invoke(pages=[duplicate, TERMS])["meta"]["skipped_names"] == [r["name"] for r in invoke()["results"][:2]]
    invoke(pages=[cli.nzfetch.Blocked("403")], expected=4)
    invoke(pages=[PAGE, cli.nzfetch.FetchError("timeout")], expected=5)
    limited = invoke(pages=[cli.nzfetch.RateLimited("429", retry_after="30")], expected=4)
    assert limited["error"]["retry_after"] == "30"


def check_offers():
    heading, rest = PAGE.split("</p>", 1)
    page = heading.replace('<p class="ft-seg-offer-h">', '<div class="ft-seg-offer"><p class="ft-seg-offer-h">')
    page += ('</p><ul><li><strong>$200:</strong> Example battery. DSC-AGC.</li>'
             '<li hidden>Withdrawn</li><li><strong>$500 &ndash; $650:</strong> Set. CSC.</li>'
             '</ul></div><ul><li>Not an offer</li></ul>' + rest)
    page = page.replace("invoice.", "invoice. One redemption per qualifying tool purchased unless stated otherwise. "
                        "Battery and Energy Set values shown are recommended retail.")
    data = invoke("--find", "“DSC–ĀGC”", pages=[page, TERMS])
    assert data["results"] == invoke("578297")["results"]
    assert data["meta"]["campaign_offers"] == ["$200: Example battery. DSC-AGC.", "$500 – $650: Set. CSC."]
    unrelated = '<div class="ft-seg-offer"><ul><li>Other promotion</li></ul></div>'
    nested = page.replace("<li><strong>$200:", "<li><p><strong>$200:").replace("DSC-AGC.</li>", "DSC-AGC.</p></li>")
    for changed in (page.replace("</html>", unrelated + "</html>"), nested):
        assert invoke(pages=[changed, TERMS])["meta"]["campaign_offers"] == data["meta"]["campaign_offers"]
    assert "One redemption" in data["meta"]["offer_conditions"] and "recommended retail" in data["meta"]["offer_conditions"]
    assert invoke()["meta"]["campaign_offers"] == []
    assert invoke()["meta"]["offer_conditions"] is None
    with patch.object(cli, "fetch", side_effect=[page, TERMS]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--find", "dsc agc"]) == 0
    assert "$500 – $650" in out.getvalue() and "One redemption" in out.getvalue()
    for args in (("--find", "’"), ("--find", "missing"), ("576882", "--find", "drill")):
        invoke(*args, expected=2)
    invoke("--find", "drill", pages=[PAGE.replace("$430.00", "?"), TERMS], expected=6)


def check_empty():
    import re
    blank = re.sub(r"<li\b.*?</li>", "", PAGE, flags=re.S)
    blank = re.sub(r'(<span class="toolbar-number">)\d+', r"\g<1>0", blank)
    empty = invoke(pages=[blank, TERMS])
    assert not empty["results"] and "No tools listed" in empty["meta"]["note"]
    invoke(pages=[blank, ""], expected=6)
    for bad in (blank.replace("</ol>", "Unavailable</ol>"), blank.replace(">0</span> Items", ">1</span> Items"),
                blank.replace("</html>", "Maintenance</html>"),
                PAGE.replace("<li ", "<article ")):
        invoke(pages=[bad, TERMS], expected=6)


def check_redirects():
    url = cli.URL
    page = PAGE
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        canonical = url.replace(cli.HOST, cli.HOST + ":443").rstrip("/") + "/#top"
        fetch.return_value = (page.encode(), "text/html", canonical)
        assert cli.fetch(url) == page
        fetch.return_value = (page.encode(), "text/html", url.rstrip("/") + "/archive")
        assert cli.lookup([])["error"]["code"] == 6


if __name__ == "__main__":
    check_offers()
    check_redirects()
    check_empty()
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
