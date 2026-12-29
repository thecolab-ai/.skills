#!/usr/bin/env python3
"""Offline tests for the NT school workbook and portal."""
import hashlib
import io
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
SUMMARY = cli.BASE + "1/resource/3/download/regional-suspension-summary-semester-1-v.1.pdf"
PDF = b"synthetic regional summary"


def source(period):
    licence = cli.LICENCE if period == "2026-s1" else "Creative Commons Attribution"
    link = cli.BASE + "1/resource/2/download/" + cli.PERIODS[period][2]
    page = f"""<html>School Suspensions <span property="dc:rights">{licence}</span>
<th>Last Updated</th><td class="dataset-details">23 October 2026</td><a href="{link}">Download</a></html>"""
    if period == "2025-s1":
        page = page.replace("</html>", f'<a href="{SUMMARY}">Summary</a></html>')
    return page, link


def workbook(change=None, corrupt=False):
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
                if val.isdecimal():
                    cells += f'<c r="{ref}"><v>{val}</v></c>'
                else:
                    strings.append(val)
                    cells += f'<c r="{ref}" t="s"><v>{len(strings)-1}</v></c>'
            body += f'<row r="{next(iter(row))[1:]}">{cells}</row>'
        return "<worksheet><sheetData>" + body + "</sheetData></worksheet>"

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="Suspensions by Region"/></sheets></workbook>')
        z.writestr("xl/worksheets/sheet1.xml", xml(rows))
        z.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<si><t>{v}</t></si>" for v in strings) + "</sst>")
        item = z.getinfo("xl/worksheets/sheet1.xml")
    raw = bytearray(out.getvalue())
    if corrupt:
        raw[item.header_offset + 30 + len(item.filename)] ^= 4
    return bytes(raw)


def invoke(*args, period="2026-s1", page=None, change=None, corrupt=False, code=0, suffix="",
           pdf=PDF, final_pdf=SUMMARY):
    html, link = source(period)
    page = html if page is None else page
    final = cli.BASE + cli.PERIODS[period][1] + suffix
    portal = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    summary = pdf if isinstance(pdf, Exception) else (pdf, "application/pdf", final_pdf)
    with patch.object(cli.time, "sleep") as pause, \
            patch.object(cli, "SUMMARY_SHA256", hashlib.sha256(PDF).hexdigest(), create=True), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[portal, (workbook(change, corrupt), {}, link),
                                                                  summary]), \
            patch.object(cli, "REGIONS", ("Darwin", "Top End")):
        data = cli.lookup(["--period", period, *args])
    if code == 0:
        assert pause.call_count == (2 if period == "2025-s1" and SUMMARY in page else 1)
        pause.assert_called_with(10)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"].startswith(cli.BASE) and data["meta"]["retrieved_at"].endswith("Z")
    return data


def old_format(rows):
    rows[0]["A1"] = rows[0]["A1"].replace("2026", "2025")
    rows[1]["C3"] = "Semester 1, 2025"
    rows[3].update(C5="11413", D5="114")
    rows[4].update(C6="9508", D6="274")
    for i in range(4, 7):
        del rows[i - 2][f"E{i}"]
    rows[5:] = [{"B12": "NT Government schools only"}]


def checks():
    invoke(page=source("2026-s1")[0].replace("</html>", "<a rel = 'next'>Next</a></html>"), code=6)
    invoke(suffix="/")
    invoke(suffix="/other", code=6)

    def clear(rows):
        del rows[6]
        del rows[3:5]

    invoke(change=clear, code=6)
    data = invoke()
    assert data["meta"]["figures_as_of"] == "2026-07-21" and not data["meta"]["partial"]
    assert [r["students_suspended"] for r in data["results"]] == [3, 4, 6]
    assert invoke("--region", "nt total")["results"][0]["sheet_row"] == 13
    assert invoke("--region", "DARWIN Region")["results"][0]["suspended_percent"] == 3
    assert invoke("--region", "Top End")["results"][0]["average_enrolment"] == 200
    older = invoke(period="2025-s1", change=old_format)
    assert older["meta"]["figures_as_of"] == "2025-07-14" and older["meta"]["total"] == 3
    assert older["meta"]["summary_url"] == SUMMARY
    assert [r["suspended_percent"] for r in older["results"]] == [1.0, 2.9, 2.1]
    total, = invoke("--region", "NT Total", period="2025-s1", change=old_format)["results"]
    assert total["students_suspended"] == 677 and total["average_enrolment"] == 32402
    assert total["sheet_row"] is None
    for options, code in (({"pdf": cli.nzfetch.FetchError("timeout")}, 5),
                          ({"pdf": cli.nzfetch.Blocked("403")}, 4),
                          ({"pdf": b"outage"}, 6), ({"final_pdf": SUMMARY + "/other"}, 6),
                          ({"page": source("2025-s1")[0].replace(SUMMARY, "")}, 6)):
        regional = invoke("--region", "Dārwin", period="2025-s1", change=old_format, **options)
        row, = regional["results"]
        assert row["students_suspended"] == 114 and row["suspended_percent"] is None
        meta = regional["meta"]
        assert meta["figures_as_of"] is None and "summary_url" not in meta
        assert meta["partial"] and "NT Total" in meta["skipped"][0] and meta["total"] == 3
        invoke("--region", "NT Total", period="2025-s1", change=old_format, code=code, **options)
    fallback = invoke(period="2025-s1", change=old_format, pdf=b"changed")
    assert [r["region"] for r in fallback["results"]] == ["Darwin Region", "Top End Region"]
    conflict = invoke(period="2025-s1", change=lambda r: (old_format(r), r[3].update(D5="113")))
    assert conflict["meta"]["skipped_count"] == 1 and "Darwin" in conflict["meta"]["skipped"][0]
    assert [r["region"] for r in conflict["results"]] == ["Top End Region", "NT Total"]
    for label in ("2026–S1", "Semester 1 2026"):
        assert invoke("--period", label, "--region", "“Tōp–End”")["results"][0]["students_suspended"] == 4
    odd = invoke(change=lambda r: r[3].update(AA5="unexpected"))
    assert odd["meta"]["skipped_count"] == 1 and "Darwin" in odd["meta"]["skipped"][0]
    duplicate = invoke(change=lambda r: r.append(r[3]))
    assert duplicate["meta"]["skipped_count"] == 1 and "Darwin" in duplicate["meta"]["skipped"][0]
    assert [r["students_suspended"] for r in duplicate["results"]] == [4, 6]
    for args in (("--region", "unknown"), ("--period", "2027"), ("--region", "")):
        invoke(*args, code=2)
    for change in (lambda r: r.pop(3), lambda r: r[3].pop("C5"), lambda r: r[3].update(E5="nan"),
                   lambda r: r[3].update(B5="Top End Region"), lambda r: r[6].update(D13="*"),
                   lambda r: r[6].update(B13="Darwin Region")):
        result = invoke(change=change)
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] >= 1
        assert result["meta"]["total"] == len(result["results"]) + result["meta"]["skipped_count"]
    invoke("--region", "Darwin", change=lambda r: r.pop(3), code=6)
    for change in (lambda r: r[2].update(C4="Other"), lambda r: r[1].update(C3="2025"),
                   lambda r: r[7].update(B15=r[7]["B15"].replace("2026", "2024"))):
        invoke(change=change, code=6)
    invoke(corrupt=True, code=6)
    page, _ = source("2026-s1")
    for bad in (page[:-10], page.replace("October", "January"), page.replace("2026</td>", "2099</td>"),
                page.replace("</html>", 'rel="next"</html>'), page.replace(cli.LICENCE, "Changed")):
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
