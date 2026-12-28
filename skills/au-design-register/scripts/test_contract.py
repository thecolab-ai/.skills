#!/usr/bin/env python3
"""Check trimmed Design Search responses without any party or image data."""
import io
import json
import sys
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
NUMBER = "202310166"


def fixtures():
    samples = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())

    def run(data, number=NUMBER, final=None):
        url = cli.SOURCE + "/internal/view/" + number
        reply = data if isinstance(data, Exception) else (json.dumps(data).encode(), "application/json", final or url)
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as fetch:
            result = cli.run([number, "--json"])
            if fetch.called:
                assert fetch.call_args.kwargs["allowed_hosts"] == {"search.ipaustralia.gov.au"}
                assert fetch.call_args.args[0] == cli.SOURCE + "/internal/view/" + number
            return result

    sample = samples[NUMBER]
    url = cli.SOURCE + "/internal/view/" + NUMBER
    for notation in (" AU 2023–10166 ", "2023 10166", "‘2023-10166’"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(json.dumps(sample).encode(), "application/json", url)) as fetch:
            data = cli.run([notation])
            assert data["results"] and data["results"][0]["application_number"] == NUMBER, data
            assert fetch.call_args.args[0] == url
    conflict = b'{"totalResults": 2,' + json.dumps(sample).encode()[1:]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(conflict, "application/json", url)):
        assert cli.run([NUMBER])["error"]["code"] == 6
    assert run(sample, final=cli.SOURCE)["error"]["code"] == 6
    assert run(sample, final=cli.SOURCE + "/internal/view/" + NUMBER + "/")["results"]
    blank = dict(sample, totalResults=0, currentOrdinal=0, result=None, details=None)
    assert run(blank)["error"]["code"] == 6
    out = run(sample)
    row, = out["results"]
    assert row["recorded_status"] == "Certified" and row["registration_number"] is None
    assert row["dates"]["registration"] == "2023-02-23" and row["dates"]["certification"] == "2023-05-01"
    assert row["dates"]["renewal_due"] == "2028-01-11" and row["in_grace_period"] is False
    assert out["meta"]["latest_data"] == "2023-05-01" and out["meta"]["paging_finished"]
    print("[PASS] fixture registration separate from certification and renewal")

    old, = run(samples["201610001"], "201610001")["results"]
    assert old["recorded_status"] == "Ceased" and old["registration_number"] == "367337"
    assert old["classifications"] == ["25-02H"] and old["dates"]["renewal_due"] is None
    assert old["dates"]["registration"] == "2016-02-29" and old["dates"]["cessation"] == "2021-01-04"
    print("[PASS] fixture ceased design, class suffix and leap day")

    mixed = deepcopy(sample)
    mixed["result"].update(product=[False, "CAR"], classifications=["12-08", None, "01-01A"])
    mixed["details"]["LocarnoClassificationBag"] = [
        {"code": "01-01A", "text": "Test class"}, None,
        {"code": "99-99", "text": "Other class"}, {"code": "12-08", "text": "Cars"}]
    data = run(mixed)
    row, = data["results"]
    assert row["products"] == ["CAR"] and row["classifications"] == ["12-08", "01-01A"]
    assert row["class_descriptions"] == {"01-01A": "Test class", "12-08": "Cars"}
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 4
    assert [s.split(":")[0] for s in data["meta"]["skipped"]] == [
        "product 1", "classification 2", "class description 2", "class description 3"]
    with patch.object(cli, "run", return_value=data), redirect_stdout(io.StringIO()) as out:
        assert cli.main([NUMBER]) == 0
    assert "01-01A Test class" in out.getvalue() and "Skipped | 4" in out.getvalue()
    mixed["result"]["product"] = [False]
    assert run(mixed)["error"]["code"] == 6

    # Optional enrichment must not erase the existing verified record.
    odd = deepcopy(sample)
    odd["details"].update(StatusIndicators=["unexpected"], LocarnoClassificationBag={})
    data = run(odd)
    assert data["results"], data
    row, = data["results"]
    assert row["products"] == ["CAR"] and row["classifications"] == ["12-08"]
    assert row["status_indicators"] is None and row["class_descriptions"] == {}
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 2
    assert "StatusIndicators" in str(data["meta"]["skipped"])
    assert "LocarnoClassificationBag" in str(data["meta"]["skipped"])

    filed_sample = deepcopy(sample)
    filed_sample["result"].update(opi=False, classifications=None, status="Filed",
                                  processingStatus=None, renewalDueDate=None)
    filed_sample["details"].update(AUOPIIndicator=False, DisplayStatusCode="Filed",
                                   AUIPRightStatusCode="FILED", AURenewalDueDate=None,
                                   AURegistrationDate=None, AUCertifiedDate=None, StatusIndicators="Awaiting Formalities")
    data = run(filed_sample)
    filed, = data["results"]
    assert filed["recorded_status"] == "Filed" and filed["classifications"] == []
    assert filed["open_to_public_inspection"] is False
    assert filed["processing_status"] is None and filed["status_indicators"] == "Awaiting Formalities"
    assert not data["meta"]["partial"] and not filed["class_descriptions"]
    with patch.object(cli, "run", return_value=data), redirect_stdout(io.StringIO()) as out:
        assert cli.main([NUMBER]) == 0
    assert "Awaiting Formalities" in out.getvalue() and "Open to public inspection no" in out.getvalue()
    print("[PASS] fixture newly filed design with opi=False and null classifications")

    for key, value in (("currentOrdinal", 2), ("nextId", "next"), ("totalResults", 0), ("details", {})):
        assert run({**sample, key: value})["error"]["code"] == 6
    for part, key, value in (("details", "ApplicationNumberText", "999999999"),
                             ("details", "DisplayStatusCode", "Ceased"), ("result", "opi", False),
                             ("result", "registrationOfficeCode", "NZ"), ("result", "product", []),
                             ("result", "priorityDate", "02 Apr 2020"), ("details", "AUFiledDate", "20231340"),
                             ("details", "AUIPRightStatusDate", "20991201"), ("details", "AUCertifiedDate", "20210101")):
        bad = deepcopy(sample)
        bad[part][key] = value
        assert run(bad)["error"]["code"] == 6
    print("[PASS] fixture truncated, paged, mismatched and nonpublic records, malformed dates")

    for number in ("", "123", "020231012", "not-known", "202310166/", "AU 367337", "NZ 202310166", "2023/10166"):
        assert run(sample, number)["error"]["code"] == 2
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    assert run(missing)["error"]["code"] == 2
    assert run(cli.nzfetch.Blocked("blocked"))["error"]["code"] == 4
    assert run(cli.nzfetch.FetchError("HTTP 500"))["error"]["code"] == 5
    error = run(cli.nzfetch.RateLimited("HTTP 429", retry_after="15"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "15"
    print("[PASS] fixture invalid number, missing page, server failure, block and rate limit")


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
