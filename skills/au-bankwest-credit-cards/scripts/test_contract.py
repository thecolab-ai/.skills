#!/usr/bin/env python3
"""Offline catalogue identity, coverage and fee checks."""
from copy import deepcopy
import json

import cli
from smoke_test import ROOT, ITEM, LISTED, catalogue, fixtures, invoke
from contract_test import audit_skill


def check():
    fixtures()
    page = catalogue(LISTED)
    invoke(replies=[page, {"data": ITEM, "links": {"self": cli.BASE + "/other"}}], code=6)
    invoke(replies=[page, {"data": ITEM, "errors": [{"title": "Incomplete data"}]}], code=6)
    invoke("--name", " ", replies=[], code=2)
    invoke("--name", "absent", replies=[page], code=2)
    invoke("--page", "2", replies=[], code=2)
    for bad in (None, {}, dict(catalogue(), errors=["unavailable"]), dict(page, links={"next": "page2"}),
                dict(page, meta={"totalRecords": 2, "totalPages": 1}),
                dict(page, meta={"totalRecords": 1, "totalPages": 2})):
        invoke(replies=[bad], code=6)
    for change in (dict(productId="../bad"), dict(isTailored=True), dict(brand="Other"),
                   dict(effectiveTo="2020-01-01T00:00:00Z"), dict(effectiveFrom="2099-01-01T00:00:00Z"),
                   dict(lastUpdated="2025-01-01T00:00:00+00:60"), dict(lastUpdated="2099-01-01T00:00:00Z")):
        invoke(replies=[catalogue(dict(LISTED, **change))], code=6)
    second = dict(LISTED, productId="second", name="Bankwest Another Card")
    ok = {"data": dict(ITEM, **second)}
    features = [dict(featureType=kind, additionalValue="Sample", additionalInfo="Conditions apply")
                for kind in ("ADDITIONAL_CARDS", "INSURANCE", "BONUS_REWARDS", "LOYALTY_PROGRAM",
                             "COMPLEMENTARY_PRODUCT_DISCOUNTS", "DIGITAL_WALLET")]
    tier = dict(second, name="Bankwest Another World Mastercard")
    detail = dict(ITEM, **tier, features=ITEM["features"] + features)
    detail["fees"] = [dict(fee, name=fee["name"].replace(" ", "–")) for fee in ITEM["fees"]]
    result = invoke("--name", "“Anōther–Mastercard”", replies=[catalogue(tier), {"data": detail}])
    assert result["results"][0]["features"] == detail["features"]
    odd = dict(ITEM, features=[*ITEM["features"], {"featureType": ["unexpected"]}])
    assert invoke(replies=[page, {"data": odd}])["results"][0]["features"] == ITEM["features"]
    # A broken optional offer must neither advertise unconditional points nor hide the card.
    for conditions in ("", None, "Damaged\ufffd"):
        bonus = dict(featureType="BONUS_REWARDS", additionalValue="500", additionalInfo=conditions)
        broken = dict(ITEM, features=[*ITEM["features"], bonus])
        doc = invoke(replies=[page, {"data": broken}])
        card, = doc["results"]
        assert card["features"] == ITEM["features"] and card["fees"] == ITEM["fees"]
        assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 0
        assert doc["meta"]["skipped_feature_count"] == len(card["skipped_features"]) == 1
        assert card["skipped_features"][0]["name"] == "BONUS_REWARDS"
        assert any("BONUS_REWARDS" in w and ITEM["name"] in w for w in doc["meta"]["warnings"])
    invoke("--name", "Another Platinum", replies=[catalogue(tier)], code=2)
    for status in (404, 410):
        missing = cli.nzfetch.FetchError("detail gone")
        missing.status = status
        doc = invoke(replies=[catalogue(None, LISTED, second), missing, ok])
        assert doc["meta"]["skipped_count"] == 2 and doc["results"][0]["productId"] == "second"
        assert [x["name"] for x in doc["meta"]["skipped"]] == ["Product 1", LISTED["name"]]
        invoke(replies=[page, missing], code=6)
        missing.retry_after = "12"
        invoke(replies=[page, missing], code=5)
    dup = invoke(replies=[catalogue(LISTED, second, LISTED), ok])
    assert [r["position"] for r in dup["meta"]["skipped"]] == [1, 3]
    assert dup["results"][0]["productId"] == "second" and dup["meta"]["partial"]
    for path, value in ((("name",), "Other"), (("lastUpdated",), "2025-05-01T00:00:00Z"),
                        (("fees",), []), (("fees", 0, "fixedAmount", "amount"), ""),
                        (("fees", 1, "rateBased", "rate"), "3%"), (("fees", 1, "currency"), "NZD"),
                        (("fees", 0, "discounts", 0, "description"), " "),
                        (("lendingRates", 2, "rate"), "nan"), (("lendingRates", 0, "rate"), "12"),
                        (("lendingRates", 3, "additionalValue"), None),
                        (("lendingRates", 3, "additionalValue"), "P0M"),
                        (("lendingRates",), ITEM["lendingRates"] + [dict(ITEM["lendingRates"][-1], rate="0.05")]),
                        (("additionalInformation", "overviewUri"), "https://example.org/"),
                        (("lendingRates",), ITEM["lendingRates"] + ITEM["lendingRates"][:1]),
                        (("constraints", 0, "additionalValue"), "0")):
        broken = deepcopy(ITEM)
        target = broken
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        d = invoke(replies=[catalogue(LISTED, second), {"data": broken}, ok])
        assert d["meta"]["partial"] and d["meta"]["skipped_count"] == 1
        assert d["meta"]["skipped"][0]["name"] == ITEM["name"]
        assert [r["productId"] for r in d["results"]] == ["second"]
        invoke("--name", "Example", replies=[page, {"data": broken}], code=6)
    invoke(replies=[cli.nzfetch.Blocked("403")], code=4)
    invoke(replies=[page, cli.nzfetch.FetchError("timeout")], code=5)
    limited = invoke(replies=[page, cli.nzfetch.RateLimited("429", retry_after="12")], code=4)
    assert limited["error"]["retry_after"] == "12"



# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch

    import runpy
    import sys

    # The live empty probe used an update cutoff. It must not pass as the unfiltered catalogue.
    empty = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    assert cli.catalogue(empty, empty["links"]["self"].split("&page=")[0]) == []
    invoke(replies=[empty], code=6)
    empty["links"]["self"] = cli.URL + "&page=1"
    for final in (cli.BASE, cli.URL + "&page=2", cli.URL.replace("CURRENT", "ALL")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(json.dumps(empty).encode(), "", final)):
            assert cli.lookup([])["error"]["code"] == 6

    def invoke_cli(args):
        with patch.object(sys, "argv", ["cli.py", *args]):
            try:
                runpy.run_path(cli.__file__, run_name="__main__")
            except SystemExit as exc:
                return exc.code
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=(json.dumps(empty).encode(), "", cli.URL + "&page=1")):
            assert invoke_cli([] + flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "No current cards listed" in out.getvalue()
    invoke(replies=[dict(empty, links={})], code=6)
    invoke(replies=[dict(empty, status="maintenance")], code=6)
    invoke(replies=[dict(empty, links={"self": cli.URL, "next": "page2"})], code=6)
    invoke(replies=[dict(empty, meta={"totalRecords": 0, "totalPages": 1})], code=6)
    invoke(replies=[dict(empty, meta={"totalRecords": 1, "totalPages": 1})], code=6)

if __name__ == "__main__":
    check_empty()
    report = audit_skill(ROOT)
    assert report["ok"], report
    check()
    print(json.dumps(report))
