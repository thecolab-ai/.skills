#!/usr/bin/env python3
"""Offline tests for the quarterly NT workbook and portal."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
LINK = "https://data.nt.gov.au/dataset/1/resource/2/download/quarter.xlsx"
PAGE = f"""<html>Wholesale Alcohol Supply by Quarter, 2026 Creative Commons Attribution
<th>Last Updated</th><td class="dataset-details">23 October 2026</td><a href="{LINK}">Download</a></html>"""


def workbook(change=None, corrupt=False, extra_notes=()):
    data = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text())
    rows = data["rows"]
    if change:
        change(rows)
    strings = []

    def xml(items):
        body = ""
        for row in items:
            cells = ""
            for ref, val in row.items():
                if val is None:
                    cells += f'<c r="{ref}" t="s"><v>9999</v></c>'
                elif val.isdecimal():
                    cells += f'<c r="{ref}"><v>{val}</v></c>'
                else:
                    strings.append(val)
                    cells += f'<c r="{ref}" t="s"><v>{len(strings)-1}</v></c>'
            body += f'<row r="{next(iter(row))[1:]}">{cells}</row>'
        return "<worksheet><sheetData>" + body + "</sheetData></worksheet>"

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="Data"/><sheet name="Notes"/></sheets></workbook>')
        z.writestr("xl/worksheets/sheet1.xml", xml(rows))
        z.writestr("xl/worksheets/sheet2.xml", xml([data["note"], *extra_notes]))
        z.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<si><t>{v}</t></si>" for v in strings) + "</sst>")
        item = z.getinfo("xl/worksheets/sheet1.xml")
    raw = bytearray(out.getvalue())
    if corrupt:
        raw[item.header_offset + 30 + len(item.filename)] ^= 4
    return bytes(raw)


def invoke(*args, page=PAGE, change=None, corrupt=False, code=0, suffix="", extra_notes=()):
    final = cli.BASE + "2026" + suffix
    portal = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    with patch.object(cli.time, "sleep") as pause, \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[portal, (workbook(change, corrupt, extra_notes), {}, LINK)]), \
            patch.object(cli, "REGIONS", ("Alice Springs", "Darwin")):
        data = cli.lookup(["--year", "2026", *args])
    if code == 0:
        pause.assert_called_once_with(10)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"].endswith("2026") and data["meta"]["retrieved_at"].endswith("Z")
    return data


def checks():
    invoke(page=PAGE.replace("</html>", "<a rel = 'next'>Next</a></html>"), code=6)
    invoke(suffix="/")
    invoke(suffix="/other", code=6)
    invoke(change=lambda rows: rows.__delitem__(slice(1, None)), code=6)
    assert not invoke(corrupt=True, code=6)["results"]
    data = invoke()
    assert len(data["results"]) == 4 and not data["meta"]["partial"]
    assert data["meta"]["dataset_updated"] == "2026-10-23" and data["meta"]["latest_data"] == "2026-06-30"
    row, = invoke("--quarter", "1", "--region", "darwin")["results"]
    assert row["sheet_row"] == 4 and row["total_litres_pac"] == 175082
    assert row["products_litres_pac"]["Cider"] == 3824
    for label, amount in (("A", "B"), ("B", "C")):
        notes = [{label+"11": "6. The following factors were used to calculate pure alcohol content from beverage volume:"},
                 {label+"12": "Full-strength beer", amount+"12": "4.8000000000000001E-2"},
                 {label+"13": "Cider", amount+"13": "0.06"},
                 {label+"14": "Cask wine", amount+"14": "nan"},
                 {label+"15": "Cider", amount+"15": "0.05"}]
        data = invoke(extra_notes=notes)
        factors = data["meta"]["pac_fractions"]
        assert factors["Full-Strength Beer"] == 0.048
        assert factors["Cider"] is None and factors["Cask Wine"] is None and factors["Mixed Spirits"] is None
    with patch.object(cli, "lookup", return_value=data), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--year", "2026"]) == 0
    assert "Full-Strength Beer 4.8%" in out.getvalue()
    # Do not infer a factor from another note or a malformed numeric string.
    header = "6. The following percentages were used to calculate pure alcohol content from beverage volume:"
    for heading, value in ((header.replace("6.", "8."), "0.07"), (header, "0.0_6")):
        bad_notes = [{"B11": heading}, {"B12": "Cider", "C12": value}]
        assert invoke(extra_notes=bad_notes)["meta"]["pac_fractions"]["Cider"] is None
    broken = invoke(change=lambda rows: rows[2].update(C3=None))
    assert len(broken["results"]) == 3 and broken["meta"]["skipped_count"] == 1
    assert "Alice Springs 2026-06-30 row 3" in broken["meta"]["skipped"][0]
    for args in (("--region", "unknown"), ("--quarter", "0"), ("--quarter", "3"), ("--region", "")):
        invoke(*args, code=2)
    for change in (lambda r: r.pop(), lambda r: r[-1].pop("L5"), lambda r: r[-1].update(C5="nan"),
                   lambda r: r[-1].update(A5="unknown"), lambda r: r[-1].update(B5="46112")):
        result = invoke(change=change)
        assert result["meta"]["partial"] and result["meta"]["total"] == 4
        assert result["meta"]["skipped_count"] == 4 - len(result["results"])
    invoke("--region", "Darwin", "--quarter", "2", change=lambda r: r.pop(), code=6)
    invoke(change=lambda r: r[0].update(C1="Changed"), code=6)
    for bad in (PAGE[:-10], PAGE.replace("October", "January"), PAGE.replace("2026</td>", "2099</td>"),
                PAGE.replace("</html>", 'rel="next"</html>')):
        invoke(page=bad, code=6)
    invoke(page=cli.nzfetch.RateLimited("429"), code=4)
    invoke(page=cli.nzfetch.Blocked("403"), code=4)
    invoke(page=cli.nzfetch.FetchError("timeout"), code=5)


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(SKILL))
