#!/usr/bin/env python3
"""Offline dental directory contract and source failure checks."""
import json
from unittest.mock import patch

from smoke_test import BODY, PAGE, ROOT, cli, fixture, fixtures, invoke
from contract_test import audit_skill


def check_empty():
    empty = BODY.splitlines(keepends=True)[0]
    fixture(6, "--postcode", "2000", body=empty)
    fixture(6, "--postcode", "2000", final=cli.CSV_URL)
    fixture(6, "--postcode", "2000", csv_final=cli.URL)
    fixture(0, "--postcode", "2000", final=cli.URL + "/", csv_final=cli.CSV_URL + "/")
    fixture(6, "--postcode", "2000", page=PAGE + '<a rel="alternate Ne&#120;t" href="?start=20">More</a>')
    fixture(0, "--postcode", "2000", page=PAGE + '<a data-rel="next" rel="next-week">Calendar</a>')
    fixture(6, "--postcode", "2000", page=PAGE + '<a rel="next">')


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    fixtures()
    query = ("--postcode", "2000")
    for args in ((), ("--invalid",), ("--postcode", "1"), ("--postcode", "9999"),
                 ("--suburb", " "), ("--suburb", "Unknown"), (*query, "--suburb", "Springfield")):
        fixture(2, *args)
    for page in ("", PAGE[:-9], PAGE.replace(".csv", ".xlsx"), PAGE.replace("2023", "2099")):
        fixture(6, *query, page=page)
    for body in (b"", BODY[:-3], BODY.rsplit(b"5440", 1)[0], BODY.replace(b"LHD", b"Town")):
        fixture(6, *query, body=body)
    for old in (b"02 9685 3345", b"Central Coast", b"2250", b"Springfield,", b"02 9685 3353"):
        body = BODY.replace(old, b"", 1)
        meta = fixture(0, *query, body=body)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"][0].startswith("line ")
    fixture(6, "--postcode", "2250", body=BODY.replace(b"02 9685 3345", b""))
    split = BODY.replace(b" (Adults) & 02 7255 3912 (Child)", b"", 1)
    assert fixture(0, *query, body=split)["meta"]["returned"] == 2
    names = BODY.replace(b"Springfield", b"Mount Sample", 1).replace(b"Springfield", b"St Johns")
    for term, expected in (("Mt. Sample", "Mount Sample"), ("Mt–Sāmple", "Mount Sample"),
                           ("Saint John’s", "St Johns"), ("St. Johns", "St Johns")):
        found = fixture(0, "--suburb", term, body=names)["results"]
        assert [r["suburb"] for r in found] == [expected]
    fixture(2, "--suburb", "Mt Sample", "--postcode", "2630", body=names)
    fixture(2, "--suburb", "Springfield", "--page", "2")
    quoted = BODY.replace(b"Springfield", b'"Springfield"', 1)
    assert fixture(0, "--suburb", "Springfield", body=quoted)["meta"]["returned"] == 2
    for bad in (b"Springfield\xff", b'"Springfield', b'Spring"field', b'Springfield"'):
        broken = BODY.replace(b"Springfield", bad, 1)
        data = fixture(0, "--suburb", "Springfield", body=broken)
        assert data["meta"]["skipped_count"] == 1
        assert "Springfield" in data["meta"]["skipped"][0].replace('"', '')
        assert [r["postcode"] for r in data["results"]] == ["2630"]
        fixture(6, "--postcode", "2250", body=broken)
    bad_labels = BODY.replace(b" (Child),", b",", 1)
    assert fixture(0, *query, body=bad_labels)["meta"]["skipped_count"] == 1
    for failure, expected in ((cli.nzfetch.FetchError("timeout"), 5),
                              (cli.nzfetch.Blocked("403"), 4),
                              (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        replies = [(PAGE.encode(), "text/html", cli.URL), failure]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            code, data = invoke(*query)
            assert code == expected and data["error"].get("retry_after") == failure.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
