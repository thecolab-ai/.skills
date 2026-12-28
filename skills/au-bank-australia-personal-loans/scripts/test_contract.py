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
    invoke("unknown", code=2)
    for page in (None, {}, dict(PAGE, links={"next": "page2"}),
                 dict(PAGE, meta=dict(totalPages=1, totalRecords=2)), dict(PAGE, data={"products": []})):
        invoke("car", page=page, code=6)
    for change in (dict(brand="Other"), dict(effectiveTo="2020-01-01T00:00:00Z"),
                   dict(lastUpdated="2099-01-01T00:00:00Z"), dict(lastUpdated="2025-01-01T00:00:00+00:60")):
        invoke("car", page=dict(PAGE, data={"products": [dict(LISTED, **change)]}), code=6)
    for change in (dict(productId="other"), dict(constraints=[]), dict(eligibility=[]), dict(lendingRates=[])):
        invoke("car", item=dict(ITEM, **change), code=6)
    late = dict(name="Late Payment Fee", feeType="LATE_PAYMENT", feeMethodUType="fixedAmount",
                fixedAmount={"amount": "0.00"})
    for bad in (dict(late, fixedAmount={}), dict(late, fixedAmount={"amount": ""}),
                dict(late, currency="USD"), dict(late, name=""), None):
        d = invoke("car", item=dict(ITEM, fees=[ITEM["fees"][0], bad, late]))
        assert d["results"] == ITEM["lendingRates"] and d["meta"]["partial"]
        assert d["meta"]["product"]["fees"] == [ITEM["fees"][0], late]
        assert d["meta"]["skipped_count"] == 1
        skip, = d["meta"]["skipped"]
        assert skip["kind"] == "fee" and skip["position"] == 2 and skip["amount"] is None
        if bad and bad["name"]:
            assert skip["name"] == late["name"]
    for fees in ([], None, [late]):
        d = invoke("car", item=dict(ITEM, fees=fees))
        assert d["meta"]["partial"] and d["meta"]["product"]["fees"] == (fees or [])
    item = deepcopy(ITEM)
    item["fees"][0]["discounts"][0]["eligibility"] = []
    d = invoke("car", item=item)
    assert d["meta"]["partial"] and not d["meta"]["product"]["fees"]
    for change in (dict(rate="4%"), dict(comparisonRate=""), dict(additionalInfo=" "),
                   dict(additionalValue=None), dict(applicationFrequency="P1Y"), dict(tiers=[])):
        item = deepcopy(ITEM)
        item["lendingRates"][1].update(change)
        d = invoke("car", item=item)
        assert d["results"] == ITEM["lendingRates"][:1] and d["meta"]["partial"]
        assert d["meta"]["skipped"][0]["position"] == 2
        item["lendingRates"].pop(0)
        invoke("car", item=item, code=6)
    item = deepcopy(ITEM)
    item["lendingRates"].append(dict(item["lendingRates"][1], comparisonRate="0.09"))
    d = invoke("car", item=item)
    assert d["results"] == ITEM["lendingRates"][:1]
    assert [s["position"] for s in d["meta"]["skipped"]] == [2, 3]
    for key in ("clean-energy", "lifestyle"):
        listed = dict(LISTED, name=cli.PRODUCTS[key])
        row = dict(ITEM["lendingRates"][0], lendingRateType="VARIABLE")
        del row["additionalValue"], row["additionalInfo"]
        d = invoke(key, page=dict(PAGE, data={"products": [listed]}),
                   item=dict(ITEM, name=listed["name"], lendingRates=[row]))
        assert d["results"] == [row] and "Unsecured" in d["meta"]["notice"]
    invoke("car", page=cli.nzfetch.Blocked("403"), code=4)
    invoke("car", item=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke("car", item=cli.nzfetch.RateLimited("HTTP 429", retry_after="9"), code=4)
    assert limited["error"]["retry_after"] == "9"


def partial_conditions():
    item = deepcopy(ITEM)
    item["constraints"].append(None)
    item["eligibility"].append({"eligibilityType": "OTHER", "additionalInfo": 1})
    item["features"] = [dict(featureType="OFFSET", additionalInfo="One account"), None]
    data = invoke("car", item=item)
    meta = data["meta"]
    assert meta["partial"] and meta["skipped_count"] == 3
    assert {s["kind"] for s in meta["skipped"]} == {"constraint", "eligibility", "feature"}
    assert all(s["name"] and s["position"] == 2 for s in meta["skipped"])
    assert meta["product"]["features"] == item["features"][:1]
    assert data["results"] == ITEM["lendingRates"]
    assert any("Incomplete product conditions" in warning for warning in meta["warnings"])
    item = deepcopy(ITEM)
    item["lendingRates"].append(None)
    data = invoke("car", item=item)
    assert data["meta"]["skipped"][0]["name"] == "Rate 3"

    au = dict(eligibilityType="RESIDENCY_STATUS", additionalValue="AU", additionalInfo="Australian resident")
    data = invoke("‘Cār’", item=dict(ITEM, eligibility=[au]))
    assert any("New Zealand" in w and "EV" in w for w in data["meta"]["warnings"])
    item = deepcopy(ITEM)
    item["lendingRates"].append(dict(item["lendingRates"][1], additionalInfo="Used–cōmbustion engine vehicles only",
                                     rate="0.05"))
    data = invoke("car", item=item)
    assert data["results"] == ITEM["lendingRates"][:1]
    assert "combustion" in data["meta"]["skipped"][0]["name"]
    assert any("rate conditions" in w and "skipped" in w for w in data["meta"]["warnings"])
    listed = dict(LISTED, name="Clean–Energy Personal Loan")
    row = dict(ITEM["lendingRates"][0], lendingRateType="VARIABLE")
    del row["additionalValue"], row["additionalInfo"]
    data = invoke("clean—energy", page=dict(PAGE, data={"products": [listed]}),
                  item=dict(ITEM, name=listed["name"], lendingRates=[row]))
    assert data["results"] == [row]


def check_empty():
    from contextlib import redirect_stdout
    import io
    # The CDR standard defines zero records and zero pages. A live 422 is an error.
    failed = json.loads((ROOT / "tests/fixtures/invalid-page.json").read_text())
    invoke("car", page=failed, code=6)
    page = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    assert invoke("car", page=page)["results"] == []
    invoke("car", page=dict(page, links={"next": "more"}), code=6)
    for flags in (["--json"], []):
        args = ['car'] + flags
        out = io.StringIO()
        with (patch.object(cli, "fetch", side_effect=[page]),
              redirect_stdout(out)):
            assert cli.main(args) == 0, out.getvalue()
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "No personal loans listed" in text

    for bad in (dict(page, errors=[]), dict(page, meta=dict(page["meta"], error="outage")),
                dict(page, links={}), dict(page, links={"self": cli.BASE}),
                dict(page, links={"self": cli.URL, "next": "page2"}),
                dict(page, meta={"totalPages": 1, "totalRecords": 0})):
        invoke("car", page=bad, code=6)
    for detail in (dict(data=ITEM, links={"self": cli.BASE + "/other"}), dict(data=ITEM, errors=["outage"])):
        with patch.object(cli, "fetch", side_effect=[PAGE, detail]):
            assert cli.lookup(["car"]).get("error", {}).get("code") == 6
    body = json.dumps(page).encode()
    for final, status in [(cli.BASE, 6), (cli.URL + "&page=2", 6), (cli.URL + "&page=1", 0)]:
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", final)):
            assert cli.lookup(["car"]).get("error", {}).get("code", 0) == status


def page_count_in_detail():
    detail = dict(data=ITEM, meta={"totalPages": 2})
    with patch.object(cli, "fetch", side_effect=[PAGE, detail]):
        data = cli.lookup(["car"])
    assert not data["results"] and data["error"]["code"] == 6


def incomplete_detail():
    url = cli.BASE + "/" + ITEM["productId"]
    detail = dict(data=ITEM, links={"self": url, "next": url + "?page=2"})
    with patch.object(cli, "fetch", side_effect=[PAGE, detail]):
        data = cli.lookup(["car"])
    assert not data["results"] and data["error"]["code"] == 6
    invoke("car", page=dict(PAGE, meta=dict(totalPages=2, totalRecords=2),
                            links={"self": cli.URL, "next": cli.URL + "&page=2"}), code=6)


def odd_conditions():
    item = deepcopy(ITEM)
    item["features"] = [{"featureType": "OTHER", "additionalInfo": "  "}]
    item["eligibility"].append(dict(eligibilityType="MIN_AGE", additionalValue=["18"], additionalInfo="Age"))
    data = invoke("car", item=item)
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 2
    assert data["meta"]["product"]["features"] == []
    assert data["meta"]["product"]["eligibility"] == ITEM["eligibility"]


if __name__ == "__main__":
    page_count_in_detail()
    incomplete_detail()
    odd_conditions()
    check_empty()
    partial_conditions()
    report = audit_skill(ROOT)
    assert report["ok"], report
    check()
    print(json.dumps(report))
