#!/usr/bin/env python3
"""Check workbook conventions and a live provider query."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET

import cli


def check_fixtures():
    data = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    cell = cli.sheet(ET.fromstring("<sheet>" + data["cell"] + "</sheet>"), [])[2]
    misplaced = data["cell"].replace('row r="2"', 'row r="3"')
    try:
        cli.sheet(ET.fromstring("<sheet>" + misplaced + "</sheet>"), [])
    except ValueError:
        pass
    else:
        raise AssertionError("Notice date assigned to a different row")
    provider = dict(A="Example provider", C="00000000000", G="Registered")
    notice = dict(provider, **cell, I="Example", J="Sample detail")
    tabs = {1: {7: {"A": "Provider Register"}, 9: data["index"]},
            2: {1: cli.PROVIDER.copy(), 2: provider, 3: dict(provider, A="Other", C="11111111111")},
            6: {1: {**cli.NOTICE, **data["notice_columns"]}, 2: notice}}
    day = date(2026, 12, 23)
    rows, info = cli.lookup(tabs, day, None)
    assert len(rows) == 1 and info["provider_rows"] == 2 and info["notice_rows"] == 1
    assert rows[0]["notices"][0]["Regulatory Notice Start Date"] == "2026-12-14"
    assert rows[0]["notices"][0]["Regulatory Notice Status"] is None
    assert cli.lookup(tabs, day, "OTHER")[0][0]["notices"] == []
    assert cli.lookup(tabs, day, "00000000000")[0] == rows
    header_only = {**tabs, 6: {1: tabs[6][1]}}
    providers, partial = cli.lookup(header_only, day, "OTHER")
    assert providers[0]["Registration Status"] == "Registered"
    assert partial["partial"] and "notices unknown" in partial["scope"]
    assert providers[0]["notices"] == [] and partial["notice_rows"] == 0
    try:
        cli.lookup(header_only, day, None)
    except ValueError:
        pass
    else:
        raise AssertionError("Header alone cannot establish an empty notices register")
    assert "7 days" in cli.lookup(tabs, date(2027, 1, 1), None)[1]["scope"]
    for when, query in [(date(2026, 12, 22), None), (day, "unknown")]:
        try:
            cli.lookup(tabs, when, query)
        except (ValueError, cli.Invalid):
            continue
        raise AssertionError("Invalid date or missing provider accepted")
    for row, key, new in [(tabs[6][1], "H", "Changed"), (notice, "C", "22222222222"),
                          (provider, "C", "11111111111"), (notice, "D", "unknown")]:
        old = row[key]
        row[key] = new
        try:
            cli.lookup(tabs, day, None)
        except (ValueError, KeyError):
            pass
        else:
            raise AssertionError("Changed source accepted")
        row[key] = old
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"PK", "", "")) as fetch:
        assert cli.run(["--notices"])["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        assert cli.run(["--notices"])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert cli.run(["--notices"])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("offline")
        assert cli.run(["--notices"])["error"]["code"] == 5


if __name__ == "__main__":
    check_fixtures()
    result = cli.run(["Aberlea"])
    assert "error" not in result, result.get("error")
    print("PASS", result["meta"]["latest_data"], result["meta"]["provider_rows"], result["meta"]["returned"])
