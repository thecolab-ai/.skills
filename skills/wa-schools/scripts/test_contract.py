#!/usr/bin/env python3
"""Offline checks for shared string and numeric Schools List cells."""
import copy
import io
import json
import sys
import zipfile
from datetime import date
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

import cli

ROOT = Path(__file__).resolve().parents[1]


def workbook(rows):
    strings, sheet = [], []
    for i in range(1, 32):
        sheet.append(f'<row r="{i}">')
        for col, value in rows.get(str(i), {}).items():
            kind = ""
            if i != 18 and not (i in (29, 30) and col == "BN"):
                strings.append(f"<si><t>{escape(value)}</t></si>")
                value = str(len(strings) - 1)
                kind = ' t="s"'
            sheet.append(f'<c r="{col}{i}"{kind}><v>{value}</v></c>')
        sheet.append("</row>")
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as book:
        book.writestr("xl/workbook.xml", "<workbook><sheets><sheet/></sheets></workbook>")
        book.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
        book.writestr("xl/worksheets/sheet1.xml", "<worksheet>" + "".join(sheet) + "</worksheet>")
    return body.getvalue()


def check_list():
    source = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    body = workbook(source)
    today = date(2026, 12, 23)
    result = cli.lookup(body, "postcode", "6725", today)
    assert result["meta"]["latest_data"] == "2026-12-23"
    assert result["meta"]["census_period"] == "2026 Semester 2"
    assert [r["total_students"] for r in result["results"]] == [395, 333]
    assert cli.lookup(body, "name", "north primary", today)["results"][0]["code"] == "5839"
    assert cli.lookup(body, "code", "5712", today)["results"][0]["street"] == "WELD STREET"
    assert cli.arguments(["--suburb", "Broome"]) == ("suburb", "broome")
    try:
        cli.lookup(body, "suburb", "broom", today)
    except cli.InvalidInput:
        pass
    else:
        raise AssertionError("partial suburb was accepted")
    for number, col, value in (("18", "A", "45000"), ("20", "A", "unknown"), ("28", "BN", "Other"),
                               ("29", "A", "5712"), ("30", "BN", ""), ("31", "A", "missing")):
        bad = copy.deepcopy(source)
        bad[number][col] = value
        try:
            cli.lookup(workbook(bad), "suburb", "broome", today)
        except (ValueError, KeyError):
            continue
        raise AssertionError(f"unrecognised change at {col}{number}")
    assert cli.run(["--postcode", "123"])["error"]["code"] == 2
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body[:-100], "", cli.URL)):
        assert cli.run(["--code", "5839"])["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("block"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="60"), 4)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            failure = cli.run(["--code", "5839"])
            assert failure["error"]["code"] == code and failure["results"] == []
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "60"


if __name__ == "__main__":
    from contract_test import audit_skill

    audit = audit_skill(ROOT)
    check_list()
    audit["checks"].append("schools_workbook")
    print(json.dumps(audit))
    sys.exit(0 if audit["ok"] else 1)
