#!/usr/bin/env python3
"""Exercise the XLSX reader against trimmed ABS headers and synthetic estimates."""
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape
import zipfile

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = SAMPLE["index"]


def fixture(change=None):
    strings = []

    def sheet(rows):
        xml = "<worksheet><sheetData>"
        for n, row in rows.items():
            xml += f'<row r="{n}">'
            for col, value in row.items():
                kind = "n"
                if isinstance(value, str):
                    kind, value = "s", len(strings)
                    strings.append(row[col])
                xml += f'<c r="{col}{n}" t="{kind}"><v>{value}</v></c>'
            xml += "</row>"
        return xml + "</sheetData></worksheet>"

    tables = [{3: {"A": SAMPLE["title"]}, 4: {"A": SAMPLE["release"]}}, {}]
    for i, item in enumerate(SAMPLE["items"], 2):
        footer = ["($m) Millions of dollars", "© Commonwealth of Australia"]
        if i != 5:
            footer.insert(0, "(t) Tonnes")
        if i >= 5:
            footer.insert(0, "na - not available")
        cols = "ABCDEFGH"
        rows = {1: {"A": f"It ranges from cell A1 to H{8+len(footer)}"},
                2: {"A": f"Table {i}: Estimates"}, 3: {"A": SAMPLE["title"]},
                5: dict(zip(cols, SAMPLE["header"])),
                6: dict(zip(cols, [0, "Australia", item, 0, 3, 5, 6, 8])),
                7: dict(zip(cols, [1, "New South Wales", item, "na" if i >= 5 else 0, 1, 2, 3, 4]))}
        rows.update({n: {"A": v} for n, v in enumerate(footer, 9)})
        tables.append(rows)
    if change:
        change(tables)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        sheets, rels = "", ""
        for i, t in enumerate(tables):
            name = f"Table {i}" if i else "Contents"
            sheets += f'<sheet name="{name}" r:id="s{i}"/>'
            rels += f'<Relationship Id="s{i}" Target="worksheets/sheet{i}.xml"/>'
            z.writestr(f"xl/worksheets/sheet{i}.xml", sheet(t))
        z.writestr("xl/workbook.xml", '<workbook xmlns:r="rels"><sheets>' + sheets + '</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", "<Relationships>" + rels + "</Relationships>")
        z.writestr("xl/sharedStrings.xml", "<sst>" +
                   "".join("<si><t>" + escape(s) + "</t></si>" for s in strings) + "</sst>")
    return buffer.getvalue()


def checks():
    blob = fixture()
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as page, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(blob, "", "")) as file, \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        out = cli.lookup(["--json"])
        assert len(out["results"]) == out["meta"]["total"] == 10
        assert out["meta"]["latest_data"] == "2024-25" and not out["meta"]["partial"]
        assert out["results"][0]["values"]["2020-21"] == 0
        wine, = cli.lookup(["--crop", "WINE", "--region", "nsw"])["results"]
        assert wine["unit"] == "tonnes" and wine["values"]["2020-21"] is None
        assert cli.lookup(["--crop", "Flowers"])["results"][1]["unit"] == "AUD million"
        for q in ["unknown", " "]:
            for arg in ["--crop", "--region"]:
                assert cli.lookup([arg, q])["error"]["code"] == 2
        clock.now.return_value = datetime(2027, 9, 1)
        assert cli.lookup([])["meta"]["stale"]
        for bad in [PAGE[:-8], PAGE * 2, PAGE.replace("202425", "202324"),
                    PAGE.replace("2026", "2030"), PAGE + '<a rel="next">']:
            page.return_value = bad
            assert cli.lookup([])["error"]["code"] == 6
        page.return_value = PAGE
        for bad in [blob[:-40], fixture(lambda t: t[3][5].update(H="2023-24")),
                    fixture(lambda t: t[6].pop(12)), fixture(lambda t: t[0][4].update(A="other"))]:
            file.return_value = (bad, "", "")
            assert cli.lookup([])["error"]["code"] == 6
        for edit in [lambda t: t[3].pop(6), lambda t: t[3][6].update(D="unknown"),
                     lambda t: t[3][6].update(A=5)]:
            file.return_value = (fixture(edit), "", "")
            doc = cli.lookup([])
            assert len(doc["results"]) == 9 and doc["meta"]["partial"]
            assert doc["meta"]["skipped"][0]["row"] == 6
            assert cli.lookup(["--crop", "artichokes", "--region", "Australia"])["error"]["code"] == 6
        file.return_value = (fixture(lambda t: t[3][6].update(t[3][7])), "", "")
        assert cli.lookup([])["meta"]["skipped_count"] == 2
        for error, code in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("503"), 5),
                            (cli.nzfetch.RateLimited("429", retry_after="20"), 4)]:
            file.side_effect = error
            e = cli.lookup([])["error"]
            assert e["code"] == code
            if error.retry_after:
                assert e["retry_after"] == "20"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
