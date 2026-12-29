#!/usr/bin/env python3
"""Check Finder response shapes and errors offline."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

from smoke_test import OUTSIDE, ROOT, cli, fixture, fixtures, invoke
from contract_test import audit_skill


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    for args in (("H1", "--page", "2"), ("H0",), ("X4",), ("Q1&",), ()):
        fixture(2, *args)
    for payload in (None, {}, [], {"data": None}, OUTSIDE, {"errors": ["error"]}):
        fixture(6, "H98765", rows=payload)
    service = OUTSIDE["data"]["Service"]
    block = service["aggregateOutHospitalFee"]
    states = block["costByState"]

    def sample(code, **changes):
        item = service | {"aggregateOutHospitalFee": block | changes}
        return fixture(code, "Q98765", rows={"data": {"Service": item}})

    empty = json.loads((ROOT / "tests/fixtures/unknown-service.json").read_text())
    missing = fixture(0, "H999999", rows=empty)
    assert missing["results"] == [] and "No service listed" in missing["meta"]["note"]
    reply = (json.dumps(empty).encode(), "application/json", missing["meta"]["data_url"])
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["H999999"]) == 0
    assert "No service listed" in out.getvalue() and missing["meta"]["source_url"] in out.getvalue()
    for extra in ({"error": "Service unavailable"}, {"errors": ["Service unavailable"]}, {"nextPage": 2}):
        fixture(6, "H999999", rows=empty | extra)
    for conflict in ({"anaesthesiaFee": {"fee50Percentile": 120}}, {"description": "Specialist care"},
                     {"aggregateItems": {"inHospital": [{"id": 123}], "outHospital": {}}}):
        changed = empty["data"]["Service"] | conflict
        fixture(6, "H999999", rows={"data": {"Service": changed}})
    api = cli.BASE + "/api/search-service"
    fixture(0, "H999999", rows=empty, final=api + "?id=H999999")
    fixture(0, "Q98765", rows=OUTSIDE, final=api + "?id=Q98765")
    for suffix in ("/", "/?id=H66", "/?id=H999999&id=Q1"):
        fixture(6, "H999999", rows=empty, final=api + suffix)
    fixture(6, "Q98765", rows=OUTSIDE, final=api)
    for field in ("aggregateOutHospitalFee", "hasSpecialistFees", "serviceId"):
        changed = empty["data"]["Service"].copy()
        del changed[field]
        fixture(6, "H999999", rows={"data": {"Service": changed}})
    fixture(6, "Q98765", rows={"data": {"Service": service | {"name": "N/A", "hasSpecialistFees": False}}})
    for change in (dict(showAlert="true"), dict(granularity="State"), dict(financialYear="2099-00"),
                   dict(financialYear="2023-25"), dict(costByState={}), dict(__typename="Changed"),
                   dict(costByState=[], fee50Percentile=None, oop50Percentile=None)):
        sample(6, **change)
    for row in (None, states[0] | {"state": {}}, states[0] | {"financialYear": "2021-22"}):
        data = sample(0, costByState=[row, *states[1:]])
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["results"][1]["median_fee_aud"] is None and data["results"][2]["median_fee_aud"]
    data = sample(0, costByState=[*states, states[0]])
    assert data["results"][1]["median_fee_aud"] is None and "NSW" in data["meta"]["skipped"][0]
    assert data["meta"]["skipped_count"] == 2 and "row 1:" in data["meta"]["skipped"][0]
    wrong_year = states[0] | {"financialYear": "2021-22"}
    data = sample(0, costByState=[wrong_year, *states])
    assert data["meta"]["skipped_count"] == 1 and data["results"][1]["median_fee_aud"] == 400
    odd = states[0] | {"state": {"abbr": "XX"}}
    assert "XX" in sample(0, costByState=[*states, odd])["meta"]["skipped"][0]
    data = sample(0, oop10Percentile=0, oop90Percentile=321)
    assert data["meta"]["national_out_of_pocket_aud"] == {"p10": 0, "p90": 321}
    assert not data["meta"]["partial"]
    for change in (dict(oop10Percentile=200, oop90Percentile=300),
                   dict(oop10Percentile=False, oop90Percentile=300), dict(oop90Percentile=300)):
        data = sample(0, **change)
        assert data["meta"]["partial"] and data["meta"]["unknown"][0]["area"] == "Australia"
        assert data["meta"]["national_out_of_pocket_aud"] == {"p10": None, "p90": 300}
        assert data["results"][0]["median_out_of_pocket_aud"] == 123
    assert sample(0, oop10Percentile=90, oop90Percentile=20)["meta"]["national_out_of_pocket_aud"] == {
        "p10": None, "p90": None}
    reply = block | dict(oop10Percentile=10, oop90Percentile=222, costByState=[odd, *states])
    body = json.dumps({"data": {"Service": service | {"aggregateOutHospitalFee": reply}}}).encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", api + "?id=Q98765")), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["Q98765"]) == 0
    assert "10th percentile 10 | 90th percentile 222" in out.getvalue()
    assert "Skipped | 1 | State row 1: XX" in out.getvalue()
    # Duplicate JSON fields must not silently overwrite a different published cost.
    ambiguous = body.replace(b'"oop90Percentile": 222', b'"oop90Percentile": 333, "oop90Percentile": 222')
    assert body != ambiguous
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(ambiguous, "", api + "?id=Q98765")):
        assert invoke("Q98765")[0] == 6
    fixture(6, "Q98765", rows={"data": {"Service": service | {"name": " N/A "}}})
    data = sample(0, bulkBilledPercent=101, fee50Percentile=False, oop50Percentile=-1)
    assert len(data["meta"]["unknown"][0]["fields"]) == 3 and data["meta"]["partial"]
    for failure, expected in ((cli.nzfetch.FetchError("timeout"), 5),
                              (cli.nzfetch.Blocked("403"), 4),
                              (cli.nzfetch.UnexpectedReply("invalid JSON"), 6),
                              (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure):
            code, data = invoke("Q98765")
            assert code == expected and data["error"].get("retry_after") == failure.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
