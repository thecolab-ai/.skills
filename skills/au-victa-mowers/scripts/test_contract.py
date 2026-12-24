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
    invoke(LIST, ["--page", "2"], 6)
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
    limited = invoke(cli.nzfetch.RateLimited("429", retry_after="30"), expected=4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
