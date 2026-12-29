#!/usr/bin/env python3
"""Check AFSA directory integrity and errors without a connection."""
import json
from unittest.mock import patch

from smoke_test import PAGE, ROOT, cli, fixture, fixtures, invoke
from contract_test import audit_skill


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(ROOT)
    fixtures()
    for args in ((), ("--number", "0"), ("--page", "2"), ("--state", "XX"), ("--firm", ""),
                 ("--name", "absent"), ("--number", "9999999"), ("--state", "WA", "--firm", "absent")):
        fixture(2, *args)
    first, last = PAGE["data"]
    args = ("--name", "trustee")
    for page in (None, {}, [], dict(PAGE, error="error"), dict(PAGE, recordsTotal=3),
                 dict(PAGE, recordsFiltered=1), dict(PAGE, data=[first]), dict(PAGE, draw=2),
                 dict(PAGE, data=[]), dict(PAGE, data=[first, first])):
        fixture(6, *args, page=page)
    duplicate = dict(PAGE, data=[first, first, last], recordsTotal=3, recordsFiltered=3)
    assert fixture(0, *args, page=duplicate)["meta"]["skipped_count"] == 2
    for bad in (None, {}, dict(first, number=[]), dict(first, name=None), dict(first, registrationType="Other")):
        page = dict(PAGE, data=[bad, last])
        meta = fixture(0, *args, page=page)["meta"]
        assert meta["partial"] and meta["returned"] == meta["skipped_count"] == 1
        fixture(6, "--number", "888881", page=page)
    for stamp in ("2099-12-01", "2023-02-29", "", None):
        bad = dict(first, registrationStatus=None, primaryOperatingDistrict="XX", firstRegisteredDate=stamp,
                   firmName=None)
        page = dict(PAGE, data=[bad, last])
        entry = fixture(0, "--number", "888881", page=page)["results"][0]
        assert not entry["first_registered"] and not entry["practitioner_status"] and len(entry["unknown_fields"]) == 4
        fixture(6, "--state", "VIC", page=page)
        assert fixture(0, "--firm", "group", page=page)["meta"]["skipped_count"] == 1
    for failure, expected in ((cli.nzfetch.FetchError("timeout"), 5),
                              (cli.nzfetch.Blocked("403"), 4),
                              (cli.nzfetch.UnexpectedReply("invalid JSON"), 6),
                              (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        with patch.object(cli.nzfetch, "fetch_json", side_effect=failure):
            code, data = invoke(*args)
            assert code == expected and data["error"].get("retry_after") == failure.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
