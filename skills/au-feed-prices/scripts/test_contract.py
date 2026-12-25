#!/usr/bin/env python3
"""Exercise report discovery, a synthetic XLSX and failure handling offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, PAGE, check_fixture


def workbook(low=110, high=130, mid=120, fields=None, basis="exclusive of GST", serial=46374):
    strings = []
    data = {}

    def add(row, col, value):
        name = ""
        while col:
            col, r = divmod(col - 1, 26)
            name = chr(65+r) + name
        tag = ""
        if isinstance(value, str):
            strings.append(value)
            value = len(strings)-1
            tag = ' t="s"'
        if value is not None:
            data.setdefault(row, []).append(f'<c r="{name}{row}"{tag}><v>{value}</v></c>')

    add(4, 4, SAMPLE["unit"])
    for j, field in enumerate(("State", "Region", "Variety"), 7):
        add(j, 3, field)
    add(15, 3, 46374)
    for i in range(45):
        col = 4+i*4
        add(7, col, "Victoria")
        add(8, col, "Area " + str(i % 12))
        add(9, col, "Hay " + str(i // 12))
        for j, label in enumerate(fields or SAMPLE["fields"]):
            add(10, col+j, label)
        for j, value in enumerate((low, high, mid) if not i else (110, 130, 120)):
            add(15, col+j, value)
    rows = "".join(f'<row r="{r}">{"".join(parts)}</row>' for r, parts in data.items())
    output = io.BytesIO()
    strings.append("AFIA shedded hay without weather damage mid-range product delivery to dairy farms " + basis)
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("xl/workbook.xml", '<book><sheet name="CONTENTS"/><sheet name="WEEKLY SUMMARY"/>'
                         '<sheet name="WEEKLY DATA"/></book>')
        archive.writestr("xl/sharedStrings.xml", "<s>" + "".join(f"<si>{v}</si>" for v in strings) + "</s>")
        archive.writestr("xl/worksheets/sheet2.xml", f'<s><c r="B7"><v>{serial}</v></c>'
                         f'<c r="A34" t="s"><v>{len(strings)-1}</v></c></s>')
        archive.writestr("xl/worksheets/sheet3.xml", '<s xmlns="urn:sheet">' + rows + '</s>')
    return output.getvalue()


RAW = workbook()


def run(expected, *args, page=PAGE, body=RAW, now=datetime(2026, 12, 19)):
    stream = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(stream), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[(body, "", "")]):
        clock.now.return_value = now
        assert cli.main(["hay", *args, "--json"]) == expected
    data = json.loads(stream.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def cases():
    check_fixture()
    data = run(0, "--variety", "hay 1")
    assert len(data["results"]) == 12 and data["meta"]["total"] == 45
    assert data["results"][0]["min_aud_t"] == 110 and data["results"][0]["max_aud_t"] == 130
    for v in (None, "N/A"):
        unknown = run(0, body=workbook(v, v, v))
        assert unknown["meta"]["partial"] and unknown["results"][0]["min_aud_t"] is None
    run(2, "--region", "unknown")
    run(2, "--variety", "")
    run(2, "--page", "2")
    for page in ("", PAGE[:-20], PAGE.replace("Weekly Insights", "Other"), PAGE.replace("18 December", "17 December", 1)):
        run(6, page=page)
    assert run(0, now=datetime(2027, 2, 1))["meta"]["stale"]
    run(6, now=datetime(2025, 1, 1))
    for raw in (RAW[:-20], workbook(None), workbook(140), workbook(mid=0), workbook(serial=46360),
                workbook(fields=["Low", "Max"]), workbook(basis="GST included")):
        run(6, body=raw)
    run(4, page=cli.nzfetch.Blocked("blocked"))
    run(5, page=cli.nzfetch.FetchError("unavailable"))
    rate = cli.nzfetch.RateLimited("HTTP 429", retry_after="40")
    assert run(4, page=rate)["error"]["retry_after"] == "40"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    report = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
