#!/usr/bin/env python3
"""Check product, term, conditions, contradictions and network failures."""
from copy import deepcopy
import json
from unittest.mock import patch

import cli
from smoke_test import ROOT, PAGE, ITEM, LISTED, fixtures, invoke
from contract_test import audit_skill


def check():
    fixtures()
    for args in (["other"], ["fixed", "--purpose", "unknown"], ["simple", "--months", "12"],
                 ["fixed", "--months", "0"], ["fixed", "--months", "6"], ["fixed", "--purpose", "investor"],
                 ["fixed", "--repayment", "interest-only"]):
        invoke(*args, code=2)
    for page in (None, {}, dict(PAGE, links={"next": "page2"}),
                 dict(PAGE, meta=dict(totalPages=1, totalRecords=2)), dict(PAGE, data={"products": []})):
        invoke("fixed", page=page, code=6)
    for change in (dict(brand="Other"), dict(effectiveTo="2020-01-01T00:00:00Z"),
                   dict(lastUpdated="2099-01-01T00:00:00Z"), dict(lastUpdated="2025-01-01T00:00:00+00:60")):
        invoke("fixed", page=dict(PAGE, data={"products": [dict(LISTED, **change)]}), code=6)
    for change in (dict(productId="other"), dict(constraints=[]), dict(fees=[]), dict(lendingRates=[])):
        invoke("fixed", item=dict(ITEM, **change), code=6)
    for path, value in ((("rate",), "4%"), (("comparisonRate",), ""), (("tiers",), []),
                        (("tiers", 0, "minimumValue"), "0.91"), (("tiers", 1, "maximumValue"), "24"),
                        (("tiers", 0, "applicabilityConditions"), []),
                        (("tiers", 0, "applicabilityConditions", 0, "additionalInfo"), " ")):
        item = deepcopy(ITEM)
        target = item["lendingRates"][1]
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        d = invoke("fixed", item=item)
        assert d["results"] == ITEM["lendingRates"][:1] and d["meta"]["partial"]
        assert d["meta"]["skipped"][0]["position"] == 2
        assert "OWNER_OCCUPIED" in d["meta"]["skipped"][0]["name"]
        invoke("fixed", "--purpose", "investor", item=item, code=6)
    item = deepcopy(ITEM)
    conflict = deepcopy(item["lendingRates"][1])
    conflict["tiers"][0]["maximumValue"] = "0.900"
    conflict["tiers"][0]["applicabilityConditions"][0]["additionalInfo"] = "Example—Schēme participants only"
    conflict["tiers"][0]["applicabilityConditions"].reverse()
    conflict["tiers"].reverse()
    conflict["comparisonRate"] = "0.07"
    item["lendingRates"].append(conflict)
    d = invoke("fixed", item=item)
    assert d["results"] == ITEM["lendingRates"][:1]
    assert [s["position"] for s in d["meta"]["skipped"]] == [2, 3]
    for key in ("variable-package", "fixed-package"):
        listed = dict(LISTED, name=cli.PRODUCTS[key])
        fee = dict(name="Complete Home Loan Package Fee", currency="AUD", feeMethodUType="fixedAmount",
                   fixedAmount={"amount": "100.00"}, feeType="PERIODIC", additionalInfo="Paid annually")
        if key == "fixed-package":
            fee.update(additionalValue="P1Y", additionalInfo="Paid in advance")
        info = cli.product(dict(ITEM, name=listed["name"], fees=[fee]), listed)
        assert info["fees"] == [fee]
    invoke("fixed", page=cli.nzfetch.Blocked("403"), code=4)
    invoke("fixed", item=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke("fixed", item=cli.nzfetch.RateLimited("HTTP 429", retry_after="9"), code=4)
    assert limited["error"]["retry_after"] == "9"


def partial_conditions():
    item = deepcopy(ITEM)
    item["constraints"].append(None)
    item["eligibility"].append({"eligibilityType": "OTHER", "additionalInfo": 1})
    item["features"] = [dict(featureType="OFFSET", additionalInfo="One account"), None]
    data = invoke("fixed", item=item)
    meta = data["meta"]
    assert meta["partial"] and meta["skipped_count"] == 3
    assert {s["kind"] for s in meta["skipped"]} == {"constraint", "eligibility", "feature"}
    assert all(s["name"] and s["position"] == 2 for s in meta["skipped"])
    assert meta["product"]["features"] == item["features"][:1]
    assert data["results"] == ITEM["lendingRates"]
    assert any("Incomplete product conditions" in warning for warning in meta["warnings"])
    item = deepcopy(ITEM)
    item["lendingRates"].append(None)
    data = invoke("fixed", item=item)
    assert data["meta"]["skipped"][0]["name"] == "Rate 3"

    fee = dict(name="Application Fee", currency="AUD", feeMethodUType="fixedAmount",
               fixedAmount={"amount": "200.00"}, discounts=[
                   dict(discountMethodUType="fixedAmount", fixedAmount={"amount": "300.00"})])
    item = dict(ITEM, fees=[fee, dict(fee, name="Other fee", currency="USD"), None],
                features=[dict(featureType="OFFSET", additionalInfo="Partial offset")])
    data = invoke("‘Fīxed’", "--purpose", "Ōwner", item=item)
    meta = data["meta"]
    assert meta["product"]["fees"] == [fee] and meta["skipped_count"] == 2
    assert [s["name"] for s in meta["skipped"]] == ["Other fee", "Fee 3"]
    assert any("already include" in w for w in meta["warnings"])
    assert any("Offset" in w for w in meta["warnings"])
    assert any("Fee data incomplete" in w for w in meta["warnings"])
    listing = dict(LISTED, name="Complete Fixed Home Loan Pāckage")
    page = dict(PAGE, data={"products": [listing]})
    row = dict(ITEM["lendingRates"][0], repaymentType="INTEREST_ONLY")
    package = dict(fee, name="Complete Home Loan Package Fee", feeType="PERIODIC", additionalValue="P1M")
    for extra in ([], [package], [package, package]):
        item = dict(ITEM, name=listing["name"], fees=ITEM["fees"] + extra, lendingRates=[row])
        data = invoke("fixed—package", "--repayment", "interest–only", page=page, item=item)
        assert data["results"] == [row] and data["meta"]["product"]["fees"] == ITEM["fees"]
        assert data["meta"]["skipped_count"] == max(1, len(extra))
        assert data["meta"]["skipped"][0]["name"] == package["name"]


def check_empty():
    page = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    # Remove the updated-since filter used to obtain the empty example.
    invoke("fixed", page=page, code=6)
    page["links"]["self"] = cli.URL + "&page=1"
    result = invoke("fixed", page=page)
    assert result["results"] == [] and result["meta"]["total"] == 0
    assert "No home loans listed" in result["meta"]["notice"]

    for bad in (dict(page, errors=[]), dict(page, meta=dict(page["meta"], error="outage")),
                dict(page, links={}), dict(page, links={"self": cli.BASE}),
                dict(page, links={"self": cli.URL, "next": "page2"}),
                dict(page, meta={"totalPages": 1, "totalRecords": 0})):
        invoke("fixed", page=bad, code=6)
    for detail in (dict(data=ITEM, links={"self": cli.BASE + "/other"}), dict(data=ITEM, errors=["outage"])):
        with patch.object(cli, "fetch", side_effect=[PAGE, detail]):
            assert cli.lookup(["fixed"]).get("error", {}).get("code") == 6
    body = json.dumps(page).encode()
    for final, status in [(cli.BASE, 6), (cli.URL + "&page=2", 6), (cli.URL + "&page=1", 0)]:
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", final)):
            assert cli.lookup(["fixed"]).get("error", {}).get("code", 0) == status


def page_count_in_detail():
    detail = dict(data=ITEM, meta={"totalPages": 2})
    with patch.object(cli, "fetch", side_effect=[PAGE, detail]):
        data = cli.lookup(["fixed"])
    assert not data["results"] and data["error"]["code"] == 6


def incomplete_detail():
    url = cli.BASE + "/" + ITEM["productId"]
    detail = dict(data=ITEM, links={"self": url, "next": url + "?page=2"})
    with patch.object(cli, "fetch", side_effect=[PAGE, detail]):
        data = cli.lookup(["fixed"])
    assert not data["results"] and data["error"]["code"] == 6
    invoke("fixed", page=dict(PAGE, meta=dict(totalPages=2, totalRecords=2),
                            links={"self": cli.URL, "next": cli.URL + "&page=2"}), code=6)


def odd_conditions():
    item = deepcopy(ITEM)
    item["features"] = [{"featureType": "OTHER", "additionalInfo": "  "}]
    item["eligibility"].append(dict(eligibilityType="MIN_AGE", additionalValue=["18"], additionalInfo="Age"))
    data = invoke("fixed", item=item)
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 2
    assert data["meta"]["product"]["features"] == []
    assert data["meta"]["product"]["eligibility"] == ITEM["eligibility"]


def invalid_discount():
    fee = dict(name="Application Fee", currency="AUD", feeMethodUType="fixedAmount",
               fixedAmount={"amount": "295.00"})
    for bad in (None, {}, [None], [dict(discountMethodUType="fixedAmount", fixedAmount={"amount": "bad"})]):
        data = invoke("fixed", item=dict(ITEM, fees=[dict(fee, discounts=bad)]))
        assert data["meta"]["product"]["fees"] == [fee]
        issue, = data["meta"]["skipped"]
        assert issue["kind"] == "discount" and issue["name"] == fee["name"]
        assert data["meta"]["partial"] and any("discount" in w for w in data["meta"]["warnings"])


def annual_fee_wording():
    listing = dict(LISTED, name=cli.PRODUCTS["fixed-package"])
    page = dict(PAGE, data={"products": [listing]})
    for description, valid in (("Paid annually.", True), ("Paid semi-annually in advance", False),
                               ("Not payable annually", False)):
        fee = dict(name="Complete Home Loan Package Fee", currency="AUD", feeMethodUType="fixedAmount",
                   fixedAmount={"amount": "100.00"}, feeType="PERIODIC", additionalInfo=description)
        item = dict(ITEM, name=listing["name"], fees=[fee])
        data = invoke("fixed-package", page=page, item=item)
        assert data["meta"]["product"]["fees"] == ([fee] if valid else []), description
        assert data["meta"]["partial"] != valid


def no_matching_term():
    item = dict(ITEM, features=[None])
    invoke("fixed", "--months", "13", item=item, code=2)


if __name__ == "__main__":
    invalid_discount()
    annual_fee_wording()
    no_matching_term()
    page_count_in_detail()
    incomplete_detail()
    odd_conditions()
    check_empty()
    partial_conditions()
    report = audit_skill(ROOT)
    assert report["ok"], report
    check()
    print(json.dumps(report))
