#!/usr/bin/env python3
"""Offline catalogue, model and specification checks."""
import json
import sys

import cli
from smoke_test import ROOT, LIST, MOWER, SLUG, ARGS, fixtures, invoke
from contract_test import audit_skill


def checks():
    fixtures()
    for args in (["--page", "0"], ["--mower", "../unknown"], ["--mower", ""], ["--page", "1", *ARGS]):
        invoke(args=args, expected=2)
    invoke(LIST, ARGS, 2)
    # Victa answers an unknown mower with the catalogue, and a page past the end with the last page.
    invoke(LIST, ["--mower", "unknown-mower"], 2, final=cli.BASE)
    card = LIST.rindex('<div class="tease tease--product">')
    last = (LIST[:card] + LIST[LIST.index("</div>\n<div class=\"pagination\">"):]).replace("result 1 to 2", "result 5 to 5")
    last = last.replace('<li class="active">', "<li>").replace(
        '<li><a href="/products/lawn-mowers?page=3"', '<li class="active"><a href="/products/lawn-mowers?page=3"')
    last = last.replace('<li><a href="/products/lawn-mowers?page=2" rel="next" data-turbo-frame="_top">&raquo;</a></li>', "")
    assert invoke(last, ["--page", "3"])["meta"]["paging_complete"]
    invoke(last, ["--page", "9"], 2, final=cli.BASE + "?page=3")
    invoke(last.replace("</html>", "<link href='?page=4' rel=next></html>"), ["--page", "3"], 6)
    for args, page in ((ARGS, MOWER), ([], LIST), (["--page", "3"], last)):
        invoke(page, args, 6, final=cli.ROOT + "/")
    invoke(LIST, ["--page", "2"], 6)
    invoke(LIST.replace("</html>", "<p>Unable to load more products</p></html>"), expected=6)
    for broken in ("", LIST[:-12], LIST.replace("of 5", "of 7"), LIST.replace('rel="next"', 'rel="other"'),
                   LIST.replace("tease--product", "changed", 1)):
        invoke(broken, expected=6)
    for broken in (LIST.replace("$399.00", "<del>$399.00</del>"), LIST.replace(SLUG, "other", 1)):
        doc = invoke(broken)
        assert doc["meta"]["partial"] and doc["meta"]["skipped_positions"] == [1]
        assert doc["results"][0]["price_aud"] == "469.00"
    for broken in (MOWER.replace("AUD", "USD"), MOWER.replace("399.00", "390.00"),
                   MOWER.replace("1120044 -", "999 -"), MOWER.replace(SLUG, "wrong"),
                   MOWER.replace("inc. GST", "ex GST"), MOWER.replace("specifications__title", "changed", 1)):
        invoke(broken, ARGS, 6)
    utility = MOWER.replace("Push Mowers", "Utility Mower").replace("/lawn-mowers/", "/utility-mower/")
    assert "/utility-mower/" in invoke(utility, ARGS)["meta"]["product"]["url"]
    for change in ("", "<del>139 cc</del>", "�"):
        doc = invoke(MOWER.replace("139 cc", change), ARGS)
        assert doc["meta"]["skipped_specs"] == [dict(section="Engine and Fuel Specs", position=2)]
        assert doc["meta"]["partial"] and doc["meta"]["returned"] == 3 and doc["results"][-1]["label"] == "Fuel"
    invoke(cli.nzfetch.Blocked("403"), expected=4)
    invoke(cli.nzfetch.FetchError("timeout"), expected=5)
    for expected, wait in ((2, None), (5, "5")):  # A 404 after a request to slow down is not proof.
        missing = cli.nzfetch.FetchError("HTTP 404")
        missing.status, missing.retry_after = 404, wait
        invoke(missing, ARGS, expected)
    limited = invoke(cli.nzfetch.RateLimited("429", retry_after="30"), expected=4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
