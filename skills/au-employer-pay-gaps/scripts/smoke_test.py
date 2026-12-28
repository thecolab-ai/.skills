#!/usr/bin/env python3
"""Replay WGEA cells and check live release coverage."""
from io import BytesIO
import json
from pathlib import Path
from xml.sax.saxutils import escape
import zipfile

import cli

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/rows.json").read_text())
INDEX = ('<html><time datetime="2026-03-03T12:00:00Z">3 March 2026</time>'
         '<h2>Download the 2024-25 Employer Gender Pay Gaps Report</h2>'
         '<a href="/sites/default/files/documents/Employer-Gender-Pay-Gaps-Spreadsheet.xlsx">Download</a></html>')


def sample(rows=ROWS, edit=lambda xml: xml):
    strings = []
    blob = BytesIO()
    with zipfile.ZipFile(blob, "w") as archive:
        archive.writestr("xl/workbook.xml", f'<workbook xmlns:r="{cli.REL[1:-3]}"><sheets>'
                         '<sheet name="2. Employers " r:id="rId2"/><sheet name="3. Corporate groups " r:id="rId3"/>'
                         '</sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<Relationships>'
                         '<Relationship Id="rId2" Target="worksheets/sheet2.xml"/>'
                         '<Relationship Id="rId3" Target="worksheets/sheet3.xml"/></Relationships>')
        archive.writestr("xl/styles.xml", edit('<styleSheet><numFmts><numFmt numFmtId="164" formatCode="0.0%"/>'
                                              '<numFmt numFmtId="165" formatCode="&quot;$&quot;#,##0"/></numFmts>'
                                              '<cellXfs><xf/><xf numFmtId="164"/><xf numFmtId="9"/><xf numFmtId="165"/></cellXfs></styleSheet>'))
        for i, kind in enumerate(("employer", "group"), 2):
            end = "X" if i == 2 else "U"
            info = (["Employer name", "Employer ABN", "Sector", "Industry (ANZSIC Division)", "Industry (ANZSIC Class)"]
                    if i == 2 else ["Corporate group name", "Sector"])
            info.append("Employer size range   (# employees)")
            labels = ["Average total remuneration GPG (%)", "Average base salary GPG (%)",
                      "Median total remuneration GPG (%)", "Median base salary GPG (%)"]
            years = ["Results based on 2024-25 WGEA Gender Equality Reporting"] + [""]*(len(info)-1)
            years += ["2024-25", "", "", "", "2023-24"]
            bands = ["Total workforce", "Upper quartile", "Upper-middle quartile", "Lower-middle quartile", "Lower quartile"]
            extra = [b+" % women" for b in bands] + [b+" - average total remuneration ($)" for b in bands]
            if i == 2:
                extra[-5] += "*"
            # Synthetic workforce values supplement the trimmed public rows.
            content = [years, info+labels+[s+" " for s in labels]+extra] + [
                row + ["0.5", "0.4", "0.5", "0.5", "0.6", "80000", "110000", "90000", "70000", "50000"]
                for row in rows[kind]]
            xml = [f'<worksheet><dimension ref="A1:{end}{len(content)+2}"/><sheetData>']
            for n, row in enumerate(content, 3):
                xml.append(f'<row r="{n}">')
                for j, value in enumerate(row):
                    ref = chr(65+j)+str(n)
                    gap = n > 4 and j >= len(info)
                    attr = ' s="1"' if gap else ""
                    if gap and j >= len(info)+8:
                        attr = ' s="2"' if j < len(info)+13 else ' s="3"'
                    if value is None:
                        xml.append(f'<c r="{ref}"{attr}/>')
                        continue
                    if not gap and not (i == 2 and n > 4 and j == 1) or value == "":
                        strings.append(value)
                        value = len(strings)-1
                        attr += ' t="s"'
                    xml.append(f'<c r="{ref}"{attr}><v>{value}</v></c>')
                xml.append("</row>")
            archive.writestr(f"xl/worksheets/sheet{i}.xml", edit("".join(xml)+"</sheetData></worksheet>"))
        archive.writestr("xl/sharedStrings.xml", edit("<sst>" + "".join(f"<si><t>{escape(t)}</t></si>"
                                                                      for t in strings) + "</sst>"))
    return blob.getvalue()


def fixture():
    rows, m = cli.parse(sample(), ["2024-25", "2023-24"])
    assert len(rows) == 8 and m["repeated_rows"] == 1 and not m["partial"]
    assert rows[1]["gaps_pct"]["2024-25"]["median_total_remuneration"] == -300.0
    assert rows[3]["gaps_pct"]["2023-24"]["median_total_remuneration"] == 0
    assert rows[4]["gaps_pct"]["2024-25"]["median_base_salary"] is None
    assert rows[7]["source_rows"] == [6, 7]


def main():
    fixture()
    print("[PASS] fixture: missing, zero, negative and repeated figures")
    data = cli.run([])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = data["meta"]
    assert m["returned"] + m["skipped_count"] + m["repeated_rows"] == m["total"] and m["returned"]
    print("[PASS] live:", m["latest_data"], m["total"], "source rows,", m["skipped_count"], "skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
