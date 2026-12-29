#!/usr/bin/env python3
"""Offline feed, coverage, time and error checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOW, SAMPLE, check_fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(*args, rows=SAMPLE["current"], names=SAMPLE["labels"], expected=0):
    with patch.object(cli, "datetime", Clock), patch.object(cli.time, "sleep"), patch.object(
            cli, "fetch", side_effect=[rows, names]), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    result = json.loads(out.getvalue())
    assert code == expected, result
    assert result["meta"]["source_url"].startswith(cli.FUTURE if "--future" in args else cli.URL)
    assert result["meta"]["retrieved_at"].endswith("Z")
    assert "coordinates" not in out.getvalue() and "148.12" not in out.getvalue()
    if expected:
        assert result["error"]["code"] == expected and not result["results"]
    return result


def check_distinct_ids():
    a, b = SAMPLE["current"]
    pair = [a, dict(b, incidentId="EXAMPLE 001")]
    assert len(invoke(rows=pair)["results"]) == 2
    assert invoke("--incident", "example-001", rows=pair)["results"] == invoke(rows=[a])["results"]
    assert invoke("--incident", "EXAMPLE 001", rows=pair)["results"][0]["customers_affected"] == 0
    invoke("--incident", "example–001", rows=pair, expected=2)
    invoke("--incident", "example-001", "--type", "planned", rows=pair, expected=2)
    broken = [dict(a, customersAffected=-1), pair[1]]
    invoke("--incident", "example-001", rows=broken, expected=6)
    assert invoke("--incident", "EXAMPLE 001", rows=broken)["results"][0]["customers_affected"] == 0


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    check_distinct_ids()
    invoke("--future", "--label", "  ", expected=2)
    invoke("--future", "--page", "2", expected=2)
    data = invoke("--label", "sample")
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == 2
    assert data["meta"]["without_label"] == 1 and data["meta"]["returned"] == 1
    assert data["meta"]["latest_data"] == "2026-12-23T23:00:00+11:00"
    assert invoke("--incident", "example-002")["results"][0]["customers_affected"] == 0
    assert invoke("--type", "planned")["results"][0]["source_status"] == "Current"
    for args in (["--incident", "   "], ["--type", "new"], ["--incident", "002"]):
        invoke(*args, expected=2)
    a, b = SAMPLE["current"]
    assert any("three hours" in w for w in invoke(rows=[b])["results"][0]["warnings"])
    invoke(rows=[], expected=6)
    for rows in ([a, {**a, "customersAffected": 11}], {"next": 2}, [{"status": "Current"}]):
        invoke(rows=rows, expected=6)
    for k, v in (("customersAffected", -1), ("startTime", "2026-12-01"), ("status", "Restored"),
                 ("reason", "damaged\ud800"),
                 ("lastUpdated", "2026-12-24T02:00:00+11:00"), ("coordinates", [[10, 11]])):
        partial = invoke(rows=[{**a, k: v}, b])
        assert partial["meta"]["skipped"] == 1 and not partial["meta"]["paging_complete"]
        assert partial["meta"]["skipped_records"] == ["incident row 1 (EXAMPLE-001)"]
        assert partial["results"] == invoke(rows=[b])["results"]
        assert partial["meta"]["total"] == 2 and partial["meta"]["latest_data"] == b["lastUpdated"]
        invoke("--incident", "EXAMPLE-001", rows=[{**a, k: v}, b], expected=6)
    assert invoke(rows=[a, a])["meta"]["skipped"] == 1
    assert invoke(rows=[None, a, {}])["meta"]["skipped_records"] == ["incident row 1", "incident row 3"]
    assert invoke("--incident", "“exāmple–001”")["results"] == data["results"]
    invoke("--incident", " – ", expected=2)
    partial = invoke(names="broken\n" + SAMPLE["labels"])
    assert partial["meta"]["skipped_records"] == ["label line 1"]
    assert partial["results"][0]["map_label"] == "Sample Town, Sample Region"
    assert invoke(names=SAMPLE["labels"] + "\n" + SAMPLE["labels"])["meta"]["skipped"] == 1
    conflict = SAMPLE["labels"] + "\n" + SAMPLE["labels"].replace("Town", "Bay")
    assert invoke(names=conflict + "\n-32,148|Other, Region")["meta"]["without_label"] == 2
    invoke("--label", "missing", names="bad\n" + SAMPLE["labels"], rows=[a], expected=6)
    for text in ("", "bad", conflict):
        invoke(names=text, expected=6)
    assert invoke(names="-32.3,145|Test, Sample")["meta"]["without_label"] == 2
    invoke(rows=cli.nzfetch.Blocked("403"), expected=4)
    invoke(names=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(rows=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    future = dict(b, status="Future", startTime="2027-01-22T09:00:00+11:00",
                  endTime="2027-01-22T14:30:00+11:00", estimatedRestoreTime=None,
                  coordinates=a["coordinates"])
    result = invoke("--future", "--label", "Sāmple–Town", "--type", "planned", rows=[future])
    assert result["meta"]["feed"] == "Future" and "Future feed" in result["meta"]["notice"]
    assert result["results"][0]["source_status"] == "Future" and not result["results"][0]["warnings"]
    assert result["results"][0]["source_end_time"] == future["endTime"]
    past = invoke("--future", rows=[dict(b, status="Future")])["results"][0]
    assert any("Scheduled start has passed" in warning for warning in past["warnings"])
    assert any("end time" in w and "Future" in w for w in past["warnings"])
    invoke("--future", rows=[a], expected=6)
    invoke("--future", rows=[], expected=6)
    invoke(rows=[future], expected=6)
    with patch.object(cli, "datetime", Clock), patch.object(cli.time, "sleep"), patch.object(
            cli, "fetch", side_effect=[[None, future], SAMPLE["labels"]]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--future"]) == 0
    assert "Skipped 1: incident row 1" in out.getvalue() and "Future feed" in out.getvalue()
    print(json.dumps(audit))



# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    with patch.object(cli.nzfetch, "fetch_bytes") as get:
        url = cli.URL + "?v=1"
        get.return_value = (b"[]", "application/json", url)
        assert cli.fetch(url, as_json=True) == []
        valid = json.dumps(SAMPLE["current"][0]).encode()
        duplicate = b'{"incidentId":"BAD","customersAffected":7,"customersAffected":0}'
        get.return_value = (b'[' + duplicate + b',' + valid + b']', "application/json", url)
        rows = cli.fetch(url, as_json=True)
        assert invoke(rows=rows)["meta"]["skipped_records"] == ["incident row 1 (BAD)"]
        invoke(rows=rows[:1], expected=6)
        get.return_value = (b"bad\xff\n" + SAMPLE["labels"].encode(), "text/plain", cli.LABELS)
        assert invoke(names=cli.fetch(cli.LABELS, as_json=False))["meta"]["skipped"] == 1
        for final in (cli.URL + "/?v=1", cli.URL, cli.URL + "?v=2", cli.LABELS + "?v=1"):
            get.return_value = (b"[]", "application/json", final)
            try:
                cli.fetch(url, as_json=True)
            except ValueError as exc:
                assert "Redirect" in str(exc)
            else:
                raise AssertionError("Changed feed accepted")
    invoke("--label", "missing", rows=[], expected=6)
    invoke("--label", "missing", expected=6)


if __name__ == "__main__":
    check_empty()
    main()
