#!/usr/bin/env python3
"""Exercise two AER pages, plan data and failures without HTTP."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
FIRST = json.loads((FIXTURES / "page.json").read_text())
SECOND = deepcopy(FIRST)
SECOND["links"]["self"] = SECOND["links"].pop("next")
SECOND["data"]["plans"][0]["planId"] = "EXA102MRG1@EME"
SECOND["data"]["plans"][0]["geography"]["excludedPostcodes"] = ["4000"]
PLAN = deepcopy(FIRST["data"]["plans"][0])
PLAN["gasContract"] = json.loads((FIXTURES / "contract-block.json").read_text())
SEARCH = ["search", "example", "gas", "4000"]
DETAIL = ["detail", "example", PLAN["planId"]]


def run(code, args, replies):
    out = io.StringIO()
    pages = iter(replies)

    def respond(url, **kwargs):
        reply = next(pages)
        if isinstance(reply, Exception):
            raise reply
        return json.dumps(reply).encode(), "application/json", url

    with patch.object(cli, "SIZE", 1), patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=respond) as get, redirect_stdout(out):
        clock.now.return_value = datetime.fromisoformat("2026-12-23T12:30:00+00:00")
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.PUBLISHER
    if code:
        assert payload["error"]["code"] == code and payload["results"] == []
    else:
        assert payload["meta"]["complete"] == (not payload["meta"].get("partial"))
        for index, call in enumerate(get.call_args_list, 1):
            assert call.kwargs["accept"] == "application/json"
            assert call.kwargs["allowed_hosts"] == {"cdr.energymadeeasy.gov.au"}
            assert call.kwargs["headers"]["x-v"] == ("3" if args == DETAIL else "1")
            if args == SEARCH:
                if index == 3 and payload["meta"].get("rescanned"):
                    assert call.args[0].endswith("&page=1&page-size=700")
                else:
                    assert f"&page={index}&page-size=1" in call.args[0]
    return payload


def fixtures():
    found = run(0, SEARCH, [FIRST, SECOND])
    assert found["meta"]["pages"] == 2 and found["meta"]["scanned"] == 2
    assert len(found["results"]) == 1 and found["results"][0]["planId"] == PLAN["planId"]
    for field, stamp, counter in (("effectiveTo", "2026-12-23T12:30:00Z", "expired"),
                                  ("effectiveFrom", "2026-12-24T00:00:00Z", "not_yet_effective")):
        inactive = deepcopy(FIRST)
        inactive["data"]["plans"][0][field] = stamp
        current = deepcopy(SECOND)
        current["data"]["plans"][0]["geography"].pop("excludedPostcodes")
        mixed = run(0, SEARCH, [inactive, current])
        assert mixed["meta"][counter] == 1 and mixed["meta"]["scanned"] == 2
        assert [r["planId"] for r in mixed["results"]] == ["EXA102MRG1@EME"]
        assert "No explicit match" in run(2, SEARCH, [inactive, SECOND])["error"]["message"]
        run(6, DETAIL, [{"data": {**PLAN, field: stamp}}])
        inactive["data"]["plans"][0][field] = "unknown"
        partial = run(0, SEARCH, [inactive, current])
        assert partial["meta"]["skipped_count"] == 1 and PLAN["planId"] in partial["meta"]["skipped"][0]
        assert partial["meta"]["scanned"] == 2 and partial["results"][0]["planId"] == "EXA102MRG1@EME"
        run(6, SEARCH, [inactive, SECOND])
    padded = deepcopy(FIRST)
    padded["data"]["plans"][0].update(brand="example ", displayName="Kāpiti’s Night–Saver")
    assert run(0, SEARCH + ["--query", "Kapitis Night-Saver"], [padded, SECOND])["results"][0]["brand"] == "example "
    assert run(0, SEARCH + ["--query", "EXAMPLE network"], [FIRST, SECOND])["meta"]["returned"] == 1
    run(2, SEARCH + ["--query", "elsewhere"], [FIRST, SECOND])
    run(2, SEARCH + ["--query", "’"], [])
    assert run(0, DETAIL, [{"data": dict(PLAN, brand="example ")}])["results"][0]["brand"] == "example "
    unnamed = dict(FIRST, data={"plans": [dict(PLAN, planId=None)]})
    assert PLAN["displayName"] in run(0, SEARCH, [unnamed, current])["meta"]["skipped"][0]
    broken = dict(FIRST, data={"plans": [None]})
    assert "row 1" in run(0, SEARCH, [broken, current])["meta"]["skipped"][0]
    run(6, SEARCH, [broken, SECOND])
    known = run(0, DETAIL, [{"data": PLAN}])
    missing = deepcopy(PLAN)
    missing["gasContract"].pop("timeZone")
    detail = run(0, DETAIL, [{"data": missing}])
    assert detail["results"] == [missing] and detail["meta"]["tariff_time_zone"] is None
    assert "time zone unknown" in detail["meta"]["notice"]
    assert known["results"] == [PLAN] and known["meta"]["tariff_time_zone"] == "LOCAL"
    missing["gasContract"]["tariffPeriod"][0].pop("singleRate")
    run(6, DETAIL, [{"data": missing}])
    for bad in ("Temporarily unavailable", True, {"rates": []}, {"rates": [None]}):
        broken = deepcopy(PLAN)
        broken["gasContract"]["tariffPeriod"][0]["singleRate"] = bad
        run(6, DETAIL, [{"data": broken}])
    window = {"days": ["MON"], "startTime": "15:00", "endTime": "21:00"}
    band = {"type": "PEAK", "displayName": "Peak", "rates": [{"unitPrice": "0.32"}], "timeOfUse": [window]}
    timed = dict(PLAN, fuelType="ELECTRICITY")
    timed["electricityContract"] = timed.pop("gasContract").copy()
    period = {"rateBlockUType": "timeOfUseRates", "timeOfUseRates": [band]}
    timed["electricityContract"]["tariffPeriod"] = [period]
    assert run(0, DETAIL, [{"data": timed}])["results"] == [timed]
    for bad in ([None], [band, {}], [dict(band, rates=[{"volume": 2}])],
                [dict(band, timeOfUse=[None])], [dict(band, timeOfUse=[dict(window, endTime="")])]):
        period["timeOfUseRates"] = bad
        run(6, DETAIL, [{"data": timed}])
    period.clear()
    period.update(rateBlockUType="singleRate", singleRate={"rates": [{"unitPrice": None}]})
    run(6, DETAIL, [{"data": timed}])
    period.clear()
    period.update(rateBlockUType="demandCharges", demandCharges=[None])
    run(6, DETAIL, [{"data": timed}])
    period["demandCharges"] = [dict(window, amount="0.50", displayName="Demand")]
    assert run(0, DETAIL, [{"data": timed}])["results"] == [timed]
    run(2, ["search", "../other", "gas", "2000"], [])
    run(2, ["detail", "example", "wrong/id"], [])
    run(2, SEARCH[:-1] + ["1000"], [FIRST, SECOND])
    duplicate = deepcopy(SECOND)
    duplicate["data"]["plans"][0]["planId"] = PLAN["planId"]
    duplicate["data"]["plans"][0]["effectiveTo"] = "2026-12-10T00:00:00Z"
    restart = {"data": {"plans": FIRST["data"]["plans"] + SECOND["data"]["plans"]},
               "links": {"self": FIRST["links"]["self"].replace("page-size=1", "page-size=700")},
               "meta": {"totalRecords": 2, "totalPages": 1}}
    fresh = run(0, SEARCH, [FIRST, duplicate, restart])
    assert fresh["meta"]["rescanned"] and fresh["meta"]["pages"] == 1
    assert fresh["results"] == found["results"] and fresh["meta"]["expired"] == 0
    run(6, SEARCH, [FIRST, duplicate, dict(restart, data={"plans": [PLAN, PLAN]})])
    run(6, SEARCH, [FIRST, duplicate, dict(restart, meta={"totalRecords": 0, "totalPages": 0})])
    run(5, SEARCH, [FIRST, duplicate, cli.nzfetch.FetchError("unavailable")])
    run(6, SEARCH, [FIRST, FIRST])
    run(6, SEARCH, [FIRST, {}])
    run(6, SEARCH, [{**FIRST, "links": {}}])
    run(6, SEARCH, [FIRST, {**SECOND, "meta": {"totalRecords": 3, "totalPages": 3}}])
    run(6, SEARCH, [{**FIRST, "data": {"plans": []}}])
    blank = (FIXTURES / "empty.json").read_bytes()
    url = json.loads(blank)["links"]["self"]
    args = ["search", "amber", "gas", "4000"]
    for flags in (["--json"], []):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(blank, "application/json", url)), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main(args + flags) == 0, out.getvalue()
        assert "No plans listed" in out.getvalue() and "retailer slug" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    outage = json.loads(blank)
    outage["meta"]["message"] = "Maintenance"
    for body, final in ((json.dumps(outage).encode(), url), (blank, url.split("?")[0]), (blank, url.replace("page=1", "page=2")),
                        (blank.replace(b"amber", b"agl"), url), (blank.replace(b"self", b"next"), url),
                        (blank.replace(b"plans", b"offers"), url), (b"<html>Maintenance</html>", url)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", final)), \
                redirect_stdout(io.StringIO()):
            assert cli.main(args + ["--json"]) == 6
    run(6, SEARCH, [dict(FIRST, links={**FIRST["links"], "next": FIRST["links"]["self"]})])
    for change in ({"planId": "EXA103MRG1@EME"}, {"gasContract": {}}, {"geography": {}},
                   {"effectiveTo": "2026-12-20T00:00:00Z"}, {"brand": "different"}, {"lastUpdated": None}):
        run(6, DETAIL, [{"data": {**PLAN, **change}}])
    run(4, SEARCH, [cli.nzfetch.Blocked("403")])
    run(5, SEARCH, [FIRST, cli.nzfetch.FetchError("unavailable")])
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(4, SEARCH, [FIRST, limited])["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture AER paging, coverage, contracts and errors")
