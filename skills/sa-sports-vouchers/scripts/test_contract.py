#!/usr/bin/env python3
"""Offline public finder contract and incomplete result checks."""
import json

from unittest.mock import patch

import cli
from smoke_test import ROOT, PAGE, fixtures, invoke
from contract_test import audit_skill


def main():
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    for args in ([], ["--location", "   "], ["--name", "Absent"], ["--page", "2"]):
        invoke(*args, code=2)
    for args, field in ((["--location", "9999"], "unknown_location"),
                        (["--activity", "Quidditch"], "unknown_activity"),
                        (["--location", "9999", "--activity", "Tennis"], "unknown_location")):
        meta = invoke(*args, code=2)["meta"]
        assert meta["partial"] and meta[field] == 1 and meta["skipped_count"] == 0
    assert invoke("--activity", "ténnis")["results"][0]["locations"] == []
    records = PAGE["value"]
    empty = invoke("--activity", "tennis", page=dict(PAGE, value=records[:0], **{
        "@odata.count": 0, "@Microsoft.Dynamics.CRM.totalrecordcount": 0}))
    assert "error" not in empty and empty["results"] == []
    from contract_test import assert_empty_text
    with patch.object(cli, "lookup", return_value=empty):
        assert_empty_text(cli.main, [], "Participation and availability are unknown")
    for page in (None, {}, dict(PAGE, value=[]), dict(PAGE, value=records[:-1]),
                 {**PAGE, "@odata.nextLink": "page2"},
                 dict(PAGE, error={"message": "Service unavailable"}), {**PAGE, "@odata.count": 4},
                 {**PAGE, "@Microsoft.Dynamics.CRM.totalrecordcountlimitexceeded": True}):
        invoke("--name", "Club", page=page, code=6)
    for bad in (None, {}, dict(records[0], orsv_locations=12), dict(records[0], orsv_providername=""),
                {k: v for k, v in records[0].items() if k != "orsv_sport"}):
        data = invoke("--name", "Club", page=dict(PAGE, value=[bad, *records[1:]]))
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["skipped"][0]["position"] == 1 and data["meta"]["returned"] == 1
    duplicate = dict(PAGE, value=[records[1], *records[1:]])
    assert invoke("--name", "Model", page=duplicate)["meta"]["skipped_count"] == 2
    assert invoke("--name", "Club", page=duplicate, code=6)["meta"]["skipped_count"] == 2
    invoke("--name", "Club", page=cli.nzfetch.Blocked("403"), code=4)
    invoke("--name", "Club", page=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke("--name", "Club", page=cli.nzfetch.RateLimited("429", retry_after="15"), code=4)
    assert limited["error"]["retry_after"] == "15"
    print(json.dumps(report))


if __name__ == "__main__":
    main()
