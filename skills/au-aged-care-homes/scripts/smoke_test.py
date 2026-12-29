#!/usr/bin/env python3
"""Exercise the XLSX parser, coverage checks and one live home."""
import io
import json
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape
import zipfile

import cli


def fixture(rows, duplicate_beds=False):
    buf = io.BytesIO()
    strings, data = [], []
    for n, fields in zip([1, 4, 5, 6], rows):
        data.append(f'<row r="{n}">')
        for col, value in fields.items():
            strings.append(f"<si><t>{escape(value)}</t></si>")
            extra = ""
            if duplicate_beds and col == "Y" and n == 5:
                strings.append("<si><t>999</t></si>")
                extra = f"<v>{len(strings)-2}</v>"
            data.append(f'<c r="{col}{n}" t="s"><v>{len(strings)-1}</v>{extra}</c>')
        data.append('</row>')
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook xmlns="urn:test"><sheets><sheet name="Notes"/>'
                   '<sheet name="AUS"/></sheets></workbook>')
        z.writestr("xl/sharedStrings.xml", '<sst xmlns="urn:test">' + ''.join(strings) + '</sst>')
        z.writestr("xl/worksheets/sheet2.xml", '<worksheet xmlns="urn:test"><sheetData>' +
                   ''.join(data) + '<row r="7000"/></sheetData></worksheet>')
    return buf.getvalue()


def check_fixtures():
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    raw = fixture(rows)

    def invoke(response, *args):
        reply = (response, "", cli.URL) if isinstance(response, bytes) else response
        with patch.object(cli, "PROGRAMS", {"Residential Care": 2}), patch.object(cli, "STATES", {"NT": 2}), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
            return cli.run(list(args) or ["--postcode", "0810"])

    assert invoke((raw, "", cli.URL.replace("?", "/?")))["results"]
    for final in (cli.PAGE, cli.URL.split("?")[0], cli.URL.replace("en-AU", "en-NZ")):
        assert invoke((raw, "", final))["error"]["code"] == 6
    assert invoke(fixture(rows, duplicate_beds=True))["meta"]["skipped"] == [
        {"source_row": 5, "home": "Regis Tiwi"}]
    result = invoke(raw)
    assert [r["operational_beds"] for r in result["results"]] == [135, 26]
    assert result["meta"]["latest_data"] == "2026-06-30"
    limited = invoke(raw, "--postcode", "0810", "--limit", "1")
    assert limited["meta"]["partial"] and limited["meta"]["matched"] == 2
    assert invoke(raw, "--suburb", "nowhere")["error"]["code"] == 2
    assert invoke(raw, "--state", "ZZ", "--name", "regis")["error"]["code"] == 2
    for bad in (raw[:-100], b"", fixture(rows[:-1]), fixture([{"A": "2025"}] + rows[1:]),
                fixture([rows[0], dict(rows[1], Y="Capacity")] + rows[2:]),
                fixture(rows[:2] + [dict(row, Y="") for row in rows[2:]])):
        assert invoke(bad)["error"]["code"] == 6
    assert invoke(cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    limited = invoke(cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    assert invoke(cli.nzfetch.FetchError("unavailable"))["error"]["code"] == 5


if __name__ == "__main__":
    check_fixtures()
    print("[PASS] fixture workbook coverage, skipped rows and operational beds")
    live = cli.run(["--name", "McLean Care Yallambee"])
    if "error" in live:
        print(live["error"])
        raise SystemExit(live["error"]["code"])
    assert live["results"] and live["results"][0]["operational_beds"] == 55, live
    assert live["results"][0]["lga"] == "Toowoomba"
    print("[PASS] live", live["meta"]["total_residential"], live["results"][0])
