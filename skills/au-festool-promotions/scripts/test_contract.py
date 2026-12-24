#!/usr/bin/env python3
"""Check campaign boundaries, two claim clocks and damaged Festool listings."""
from datetime import date
import json
import sys

import cli
from smoke_test import ROOT, PAGE, TERMS, fixtures, invoke
from contract_test import audit_skill


def checks():
    fixtures()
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
                          ("backorder", "in-stock"), ("576882.html", "576880.html")):
        page = PAGE.replace(before, after, 1)
        m = invoke(pages=[page, TERMS])["meta"]
        assert m["partial"] and m["skipped_positions"] == [1] and m["returned"] == 2
        invoke("576882", pages=[page, TERMS], expected=6)
    duplicate = PAGE.replace("578297", "576882").replace("$430.00", "?")
    assert invoke(pages=[duplicate, TERMS])["meta"]["skipped_positions"] == [1, 2]
    invoke(pages=[cli.nzfetch.Blocked("403")], expected=4)
    invoke(pages=[PAGE, cli.nzfetch.FetchError("timeout")], expected=5)
    limited = invoke(pages=[cli.nzfetch.RateLimited("429", retry_after="30")], expected=4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
