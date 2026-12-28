#!/usr/bin/env python3
"""Offline product identity, missing rates and incomplete catalogue checks."""
from copy import deepcopy
import json

import cli
from smoke_test import ROOT, PAGE, DETAIL, invoke, fixtures
from contract_test import audit_skill


def main():
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    for args in (["bad"], ["up", " "], ["up", "Saver"], ["up", "missing"], ["up", "--page", "2"]):
        invoke(*args, code=2)
    a, b = PAGE["data"]["products"]
    from unittest.mock import patch
    twin = dict(b, name="Exámple–Saver")
    page = dict(PAGE, data={"products": [a, twin]})
    with patch.object(cli, "fetch", side_effect=[page, DETAIL, {"data": twin}]):
        assert len(cli.lookup(["up", "example saver"])["results"]) == 2
    bad_twin = {"data": dict(twin, fees=[{}])}
    with patch.object(cli, "fetch", side_effect=[page, DETAIL, bad_twin]):
        partial = cli.lookup(["up", "example saver"])
        assert partial["results"] == [DETAIL["data"]]
        m = partial["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["total"] == 2 and m["returned"] == 1
        assert m["skipped"][0]["product_id"] == b["productId"] and m["skipped"][0]["position"] == 2
    with patch.object(cli, "fetch", side_effect=[page, bad_twin, bad_twin]):
        assert cli.lookup(["up", "example saver"])["error"]["code"] == 6
    invoke("up", page=dict(PAGE, links={}), code=6)
    for period in ("P1M", "P4M", "P04M"):
        intro = dict(depositRateType="INTRODUCTORY", rate="0.001", additionalValue=period,
                     additionalInfo="For a period of 4 months from opening", applicationFrequency="P1M")
        data = invoke("up", "Example", detail={"data": dict(DETAIL["data"], depositRates=[intro])})
        assert data["results"][0]["depositRates"] == [intro]
        assert ("duration differs" in str(data["meta"]["warnings"])) == (period == "P1M")
    malformed = deepcopy(DETAIL)
    malformed["data"]["depositRates"][1]["tiers"][0]["applicabilityConditions"] = [{}]
    invoke("up", "Example", detail=malformed, code=6)
    invoke("up", "Example", detail={"data": dict(DETAIL["data"], isTailored=0)}, code=6)
    endpoint = "https://api.up.com.au/cds-au/v1/banking/products/example"
    invoke("up", "Example", detail=dict(DETAIL, links={"self": endpoint}))
    for links in ({"self": endpoint + "-wrong"}, {"self": endpoint, "next": endpoint + "?page=2"}):
        invoke("up", "Example", detail=dict(DETAIL, links=links), code=6)
    empty = invoke("up", "Other Saver", detail={"data": b})
    assert "Rate unknown" in str(empty["meta"]["warnings"]) and "Fees unknown" in str(empty["meta"]["warnings"])
    assert "depositRates" not in empty["results"][0]
    url = "https://api.up.com.au/cds-au/v1/banking/products" + cli.QUERY
    for links in ({"self": url + "&page=2"}, {"last": url + "&page=2"},
                  {"prev": url}, {"self": url.replace("CURRENT", "FUTURE")}):
        invoke("up", page=dict(PAGE, links=links), code=6)
    invoke("up", "Example", detail=dict(DETAIL, errors=[{"title": "Unavailable"}]), code=6)
    for page in (None, {}, dict(PAGE, data={"products": []}), dict(PAGE, data={"products": [a]}),
                 dict(PAGE, data={"products": [a, a]}), dict(PAGE, links={"next": "page2"}),
                 dict(PAGE, meta={"totalPages": 2, "totalRecords": 2})):
        invoke("up", page=page, code=6)
    for bad in (None, {}, dict(b, brand="Other"), dict(b, effectiveTo="2020-01-01T10:00:00Z"),
                dict(b, productId="../other"), dict(b, lastUpdated="yesterday")):
        page = dict(PAGE, data={"products": [a, bad]})
        assert invoke("up", page=page)["meta"]["skipped_count"] == 1
        assert invoke("up", "Example Saver", page=page)["meta"]["partial"]
        invoke("up", "example", page=page, code=6)
    for change in (dict(name="Wrong"), dict(productId="wrong"), dict(effectiveFrom="2024-04-04T00:00:00Z"),
                   dict(fees=[{}]), dict(depositRates=[{"rate": "5%", "depositRateType": "BONUS"}])):
        invoke("up", "Example", detail={"data": dict(DETAIL["data"], **change)}, code=6)
    broken = deepcopy(DETAIL)
    broken["data"]["depositRates"][1]["tiers"][0]["minimumValue"] = "invalid"
    invoke("up", "Example", detail=broken, code=6)
    invoke("up", page=cli.nzfetch.Blocked("403"), code=4)
    invoke("up", "Example", detail=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke("up", page=cli.nzfetch.RateLimited("429", retry_after="15"), code=4)
    assert limited["error"]["retry_after"] == "15"
    print(json.dumps(report))


def check_empty():
    from unittest.mock import patch

    # Replay the extra filter used to obtain these replies. An empty subset
    # cannot establish that the bank's unfiltered account list is empty.
    since = "&updated-since=2026-12-26T17%3A00%3A00Z"
    for bank, (host, _) in cli.BANKS.items():
        raw = (ROOT / f"tests/fixtures/empty-{bank}.json").read_bytes()
        page = json.loads(raw)
        with patch.object(cli, "QUERY", cli.QUERY + since):
            result = invoke(bank, page=page)
            assert not result["results"] and "No accounts listed" in str(result["meta"]["warnings"])
        if bank != "macquarie":
            invoke(bank, page=page, code=6)
        page["links"]["self"] = page["links"]["self"].split("&updated-since=")[0]
        raw = json.dumps(page).encode()
        assert invoke(bank, page=page)["results"] == []
        wrong_page = page["links"]["self"] + "&page=2"
        for bad in (dict(page, links={}), dict(page, links=dict(page["links"], self=wrong_page)),
                    dict(page, errors=[{}]), dict(page, meta=dict(page["meta"], totalPages=1)),
                    dict(page, links=dict(page["links"], next="page2"))):
            invoke(bank, page=bad, code=6)
        base = f"https://{host}/cds-au/v1/banking/products"
        with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
            reordered = "&".join(reversed(cli.QUERY[1:].split("&")))
            fetch.return_value = raw, "application/json", base + "/?page=1&" + reordered
            assert "error" not in cli.lookup([bank])
            for suffix in ("", "?page-size=100", cli.QUERY + "&page=2", cli.QUERY + "&effective=FUTURE",
                           cli.QUERY.replace("CURRENT", "FUTURE"), "/other" + cli.QUERY):
                fetch.return_value = raw, "application/json", base + suffix
                assert cli.lookup([bank])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        base = "https://api.up.com.au/cds-au/v1/banking/products"
        fetch.side_effect = [(json.dumps(PAGE).encode(), "application/json", base + cli.QUERY),
                             (json.dumps(DETAIL).encode(), "application/json", base + "/other")]
        assert cli.lookup(["up", "example"])["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    main()
