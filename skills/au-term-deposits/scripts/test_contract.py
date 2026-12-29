#!/usr/bin/env python3
"""Check term matching and incomplete or damaged disclosures without network access."""
from copy import deepcopy
from datetime import datetime, timezone
import json
from unittest.mock import patch

import cli
from smoke_test import ROOT, PAGE, ITEM, LISTED, invoke, fixtures
from contract_test import audit_skill


def check_conflicts():
    base, other_term = ITEM["depositRates"]
    periodic = [dict(base, applicationFrequency=f"P{n}M") for n in (1, 3, 6, 12)]
    conflict = dict(periodic[-1], rate="0.019")
    item = dict(ITEM, depositRates=[other_term, *periodic, conflict])
    d = invoke("bankwest", "--months", "12", item=item)
    assert d["results"] == periodic[:3]
    meta = d["meta"]
    assert meta["partial"] and meta["skipped_count"] == 2 and meta["returned"] == 3
    assert [s["position"] for s in meta["skipped"]] == [5, 6]
    assert all(s["name"] == "P12M PERIODIC P12M" for s in meta["skipped"])
    assert all("conflict" in s["reason"].lower() for s in meta["skipped"])
    invoke("bankwest", "--months", "12", item=dict(ITEM, depositRates=[periodic[-1], conflict]), code=6)

    for index in (0, 1):
        for bound in ("minimumValue", "maximumValue"):
            formatted = deepcopy(conflict)
            tier = formatted["tiers"][index]
            tier[bound] = "0" + tier[bound] + ".00"
            formatted["tiers"].reverse()
            original = deepcopy(formatted)
            data = invoke("bankwest", "--months", "12",
                          item=dict(ITEM, depositRates=[*periodic, formatted]))
            assert data["results"] == periodic[:3] and data["meta"]["partial"]
            assert [s["position"] for s in data["meta"]["skipped"]] == [4, 5]
            assert formatted == original
    tiers = deepcopy(conflict["tiers"])
    tiers[1].update(minimumValue="15000", maximumValue="30000")
    precise = deepcopy(conflict)
    precise["tiers"][1]["maximumValue"] = "15000.00000000000000000000000001"
    distinct = [*periodic, precise, dict(conflict, tiers=tiers), dict(conflict, additionalInfo="New funds only"),
                dict(periodic[-1], rate="0.0110"), other_term]
    d = invoke("bankwest", item=dict(ITEM, depositRates=distinct))
    assert not d["meta"]["partial"] and d["results"] == distinct


def main():
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    assert invoke("“Bānk–West”")["results"] == ITEM["depositRates"]
    for alias, key in (("ME Go", "mego"), ("myBOQ", "myboq")):
        _, brand, name = cli.BANKS[key]
        listing = dict(LISTED, brand=brand, name=name)
        assert invoke(alias, page=dict(PAGE, data={"products": [listing]}),
                      item=dict(ITEM, **listing))["meta"]["product"]["name"] == name
    damaged = dict(ITEM, depositRates=[None, {"additionalValue": "P7M"}, *ITEM["depositRates"]])
    data = invoke("bankwest", item=damaged)
    assert [s["name"] for s in data["meta"]["skipped"]] == ["Unreadable rate", "P7M"]
    assert data["results"] == ITEM["depositRates"]
    check_conflicts()
    base = "https://open-api.bankwest.com.au/bwpublic/cds-au/v1/banking/products"
    invoke("bankwest", catalogue_url=base + "/?page-size=100&product-category=TERM_DEPOSITS&effective=CURRENT")
    empty = json.loads((ROOT / "tests/fixtures/empty-future.json").read_text())
    assert cli.empty_catalogue(empty)
    invoke("bankwest", page=empty, code=6)  # The captured self link is for FUTURE.
    current = dict(empty, links={"self": empty["links"]["self"].replace("FUTURE", "CURRENT")})
    data = invoke("bankwest", page=current, catalogue_url=current["links"]["self"])
    assert data["results"] == [] and data["meta"]["warnings"] and data["meta"]["total"] == 0
    for bad in (dict(current, links={}), dict(current, errors=["maintenance"]),
                dict(current, meta={"totalRecords": False, "totalPages": 0}),
                dict(current, links=dict(current["links"], next="page2"))):
        invoke("bankwest", page=bad, code=6)
    invoke("bankwest", catalogue_url=base, code=6)
    invoke("bankwest", page=dict(PAGE, errors=[{"title": "Maintenance"}]), code=6)
    invoke("bankwest", page=dict(PAGE, links={"last": base + cli.QUERY + "&page=2"}), code=6)
    detail = dict(data=ITEM, links={"next": "page2"})
    replies = [(json.dumps(body).encode(), "application/json", url)
               for body, url in [(PAGE, base + cli.QUERY), (detail, base + "/" + LISTED["productId"])]]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
        data = cli.lookup(["bankwest"], datetime(2026, 12, 23, tzinfo=timezone.utc))
        assert data["error"]["code"] == 6 and not data["results"]
    maturity = ITEM["depositRates"][1]
    conflict = dict(maturity, rate="0.03", applicationFrequency=maturity["additionalValue"])
    invoke("bankwest", "--months", "3", item=dict(ITEM, depositRates=[maturity, conflict]), code=6)
    invoke("bankwest", catalogue_url=base + cli.QUERY.replace("CURRENT", "ALL"), code=6)
    invoke("bankwest", detail_url=base + "/other", code=6)
    for counts in (dict(totalRecords=True, totalPages=1), dict(totalRecords=1, totalPages=True)):
        invoke("bankwest", page=dict(PAGE, meta=counts), code=6)
    invoke("unknown", code=2)
    for args in (["--page", "2"], ["--months", "0"], ["--months", "13"], ["--months", "3.5"]):
        invoke("bankwest", *args, code=2)
    for page in (None, {}, dict(PAGE, links={"next": "page2"}), dict(PAGE, data={"products": []}),
                 dict(PAGE, meta=dict(totalRecords=1, totalPages=2)),
                 dict(PAGE, meta=dict(totalRecords=2, totalPages=1), data=dict(products=[LISTED, LISTED]))):
        invoke("bankwest", page=page, code=6)
    for bad in (dict(effectiveTo="2026-04-04T00:00:00Z"), dict(productId="../wrong"), dict(brand="Other"),
                dict(lastUpdated="2030-01-01T00:00:00Z"), dict(isTailored=True)):
        invoke("bankwest", page=dict(PAGE, data=dict(products=[dict(LISTED, **bad)])), code=6)
    for bad in (dict(depositRates=[]), dict(productId="other"), dict(constraints=[]), dict(lastUpdated="today")):
        invoke("bankwest", item=dict(ITEM, **bad), code=6)
    for key, day in (("lastUpdated", "2026-03-10"), ("effectiveFrom", "2026-02-01"), ("effectiveTo", "2027-01-01")):
        for offset, code in (("+11:00", 0), ("+11:74", 6), ("-04:60", 6), ("+24:00", 6)):
            fields = {key: day + "T10:00:00" + offset}
            page = dict(PAGE, data=dict(products=[dict(LISTED, **fields)]))
            invoke("bankwest", page=page, item=dict(ITEM, **fields), code=code)
    for change in (dict(rate="4%"), dict(additionalValue="P5M"), dict(applicationFrequency=None),
                   dict(applicationFrequency="P200M"), dict(tiers=[])):
        item = deepcopy(ITEM)
        item["depositRates"][0].update(change)
        d = invoke("bankwest", item=item)
        assert d["meta"]["partial"] and d["meta"]["skipped"][0]["position"] == 1
        assert d["results"] == ITEM["depositRates"][1:]
        invoke("bankwest", "--months", "12", item=item, code=6)
    invoke("bankwest", page=cli.nzfetch.Blocked("403"), code=4)
    invoke("bankwest", item=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke("bankwest", page=cli.nzfetch.RateLimited("429", retry_after="15"), code=4)
    assert limited["error"]["retry_after"] == "15"
    print(json.dumps(report))


if __name__ == "__main__":
    main()
