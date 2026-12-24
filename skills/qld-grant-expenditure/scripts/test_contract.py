#!/usr/bin/env python3
"""Offline checks for QGIP annual resource selection, pagination and amounts."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PACKAGE, PAGE, fixtures, invoke


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    fixtures()
    args = ["2024-25", "Palm Island"]
    row, = PAGE["records"]
    for invalid in ([], ["2020-21", "arts"], ["2024-26", "arts"], ["2025-26", "arts"],
                    ["2024-25", " "], [*args, "--page", "0"], [*args, "--bad"]):
        invoke(*invalid, expected=2)
    empty = dict(PAGE, total=0, records=[])
    data = invoke(*args, page=empty)
    assert data["meta"]["total"] == 0 and "No match in this file" in data["meta"]["notice"]
    from contract_test import assert_empty_text
    with patch.object(cli, "lookup", return_value=data):
        assert_empty_text(cli.main, [], "Other payments unknown")
    later = invoke(*args, "--page", "2", page=dict(empty, offset=25))["meta"]
    assert later["total"] == 0 and later["paging_complete"]
    invoke(*args, "--page", "3", page=dict(PAGE, total=26, offset=50, records=[]), expected=2)
    with patch.object(cli.nzfetch, "fetch_json", return_value={"success": True, "error": "x", "result": empty}):
        assert cli.lookup(args)["error"]["code"] == 6
    last = invoke(*args, "--page", "2", page=dict(PAGE, total=26, offset=25))["meta"]
    assert last["next_page"] is None and not last["paging_complete"]
    first = dict(PAGE, total=26, records=[dict(row, _id=i) for i in range(1, 26)])
    assert invoke(*args, page=first)["meta"]["next_page"] == 2
    for changes in ({"total": 2}, {"fields": PAGE["fields"][:-1]}, {"resource_id": "wrong"},
                    {"offset": 1}, {"q": "other"}, {"total_was_estimated": True},
                    {"records": [{**row, cli.AMOUNT: True}]}):
        invoke(*args, page={**PAGE, **changes}, expected=6)
    for value in (0, "0"):
        fields = [dict(f, type="text") if f["id"] == cli.AMOUNT and value == "0" else f
                  for f in PAGE["fields"]]
        record = {**row, cli.AMOUNT: value, cli.AGREEMENT: None, "Program title": None}
        result, = invoke(*args, page=dict(PAGE, fields=fields, records=[record]))["results"]
        assert result[cli.AMOUNT] == value and result[cli.AGREEMENT] is None
    item, = PACKAGE["resources"]
    invoke(*args, package=dict(PACKAGE, resources=[dict(item, last_modified="invalid")]), expected=6)
    invoke(*args, package=dict(PACKAGE, resources=[item, item], num_resources=2), expected=6)
    invoke(*args, failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke(*args, failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(*args, failure=cli.nzfetch.RateLimited("429", retry_after="12"), expected=4)
    assert limited["error"]["retry_after"] == "12"
    print(json.dumps(report))


if __name__ == "__main__":
    with patch.object(cli.time, "sleep") as pause:
        main()
        pause.assert_any_call(10)
