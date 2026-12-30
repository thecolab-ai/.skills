#!/usr/bin/env python3
"""Exercise B20 and B21 workbook parsing without network access."""
import calendar
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def book(product, changes):
    code = cli.PRODUCTS[product][0].lower()
    source, info = json.loads((ROOT / f"tests/fixtures/{code}.json").read_text())
    cells = source.copy()
    # Fill just the intervening month headers between the two excerpted observations.
    start = cli.excel_date(cells["A6"])
    for row in range(7, max(int(k[1:]) for k in cells if k.startswith("A"))):
        y, m = divmod(start.month - 1 + row - 6, 12)
        year, month = start.year + y, m + 1
        day = date(year, month, calendar.monthrange(year, month)[1])
        cells["A" + str(row)] = str((day - date(1899, 12, 30)).days)
    cells.update(changes)
    strings, buffer = [], io.BytesIO()
    with cli.ZipFile(buffer, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                         '<workbookPr/><sheets><sheet name="Data" r:id="rId3"/>'
                         '<sheet name="Table Description" r:id="rId4"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<rels><rel Id="rId3" Target="worksheets/sheet1.xml"/>'
                         '<rel Id="rId4" Target="worksheets/sheet2.xml"/></rels>')
        for n, items in enumerate((cells, info), 1):
            entries = []
            for key, v in items.items():
                if isinstance(v, tuple):
                    kind, value = v
                    entries.append(f'<c r="{key}" t="{kind}"><v>{value}</v></c>')
                    continue
                if v is None:
                    continue
                if v == "#N/A":
                    entries.append(f'<c r="{key}" t="e"><v>{v}</v></c>')
                    continue
                try:
                    float(v)
                except ValueError:
                    entries.append(f'<c r="{key}" t="s"><v>{len(strings)}</v></c>')
                    strings.append(f"<si><t>{v}</t></si>")
                else:
                    entries.append(f'<c r="{key}"><v>{v}</v></c>')
            archive.writestr(f"xl/worksheets/sheet{n}.xml", "<worksheet><sheetData><row>" + "".join(entries)
                             + "</row></sheetData></worksheet>")
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
    return buffer.getvalue()


def invoke(*args, expected=0, changes=None, body=None, failure=None, year=2026, final_url=None):
    out = io.StringIO()
    if body is None:
        body = book(args[0] if args and args[0] in cli.PRODUCTS else "special", changes or {})

    def reply(url, **kwargs):
        return body, "", url if final_url is None else final_url

    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure or reply):
        clock.now.return_value = datetime(year, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"].startswith(cli.PAGE) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    standard = invoke("standard")
    m = standard["meta"]
    assert m["latest_data"] == "2026-12-07" and m["latest_month"] == m["month"] == "2026-11"
    assert m["paging_complete"] and not m["partial"] and m["returned"] == m["total"] == 9
    assert [r["rate_percent_pa"] for r in standard["results"]] == [
        6.43, None, 5.32, 5.48, 5.59, 5.84, 5.92, 6.08, 6.19]
    assert standard["results"][1]["availability"] == "not published"
    early = invoke("standard", "--month", "2004-12")
    assert early["results"][1]["term"] == "Capped" and early["results"][1]["rate_percent_pa"] == 11.17
    assert early["results"][4]["availability"] == "not published" and not early["meta"]["partial"]
    special = invoke("special", "--month", "2026-11")
    assert [r["rate_percent_pa"] for r in special["results"]] == [4.73, 4.88, 5.13, 5.24, 5.44, 5.59, 5.70]
    assert invoke("special", "--month", "2017-01")["results"][1]["rate_percent_pa"] == 4.48
    normalised = invoke("‘Spēciāl’", "--month", "2026–11", changes={"B2": "6–mōnths"})
    assert normalised["results"] == special["results"] and normalised["meta"]["month"] == "2026-11"
    bad_ref = invoke("special", changes={"C124": ("s", "999999")})
    assert bad_ref["meta"]["skipped_count"] == 1 and "1 year" in bad_ref["meta"]["skipped"][0]
    assert bad_ref["results"] == special["results"][:1] + special["results"][2:]
    ambiguous = invoke("special", changes={"C124": ("n", "1</v><v>9")})
    assert ambiguous["meta"]["skipped"] == bad_ref["meta"]["skipped"]
    invoke("special", changes={"A124": ("n", "46356</v><v>46355")}, expected=6)
    invoke("special-", expected=2)
    invoke("special", changes={"B2": "−6 months"}, expected=6)
    damaged = book("special", {"C124": "#N/A"})
    broken = invoke("special", "--month", "2026-11", body=damaged)
    assert broken["meta"]["partial"] and broken["meta"]["skipped_count"] == 1
    assert "1 year" in broken["meta"]["skipped"][0]
    assert broken["results"] == special["results"][:1] + special["results"][2:]
    assert len(invoke("special", "--month", "2017-01", body=damaged)["results"]) == 7
    for location in ("A124", "C5", "B1"):
        invoke("special", changes={location: "#N/A"}, expected=6)
    for bad in (None, "1E", "7.1E-2", "1E+3", "1E-500", "NaN", ".."):
        broken = invoke("special", changes={"C124": bad})
        meta = broken["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 7 and meta["returned"] == 6
        assert "1 year" in meta["skipped"][0] and broken["results"][1]["term"] == "18 months"
    assert invoke("standard", changes={"F269": None})["meta"]["partial"]
    for month in ("2016-12", "2026-12", "2026-13", "unknown"):
        invoke("special", "--month", month, expected=2)
    invoke("standard", "--month", "2004-11", expected=2)
    for product in ("standard", "special"):
        for bad_args in (("--month", "bad"), ("--month", "2026-13"), ("--month",)):
            error = invoke(product, *bad_args, expected=2)
            assert error["meta"]["source_url"] == cli.PAGE + cli.PRODUCTS[product][1], error
    invoke("special", "--page", "2", expected=2)
    invoke("unknown", expected=2)
    invoke("special", year=2025, expected=6)
    assert "stale" in invoke("special", year=2027)["meta"]["notice"]
    for changes in ({"F4": "NZD"}, {"B5": "MTGE.MBI.F"}, {"I5": "added"}, {"B2": "1 year"},
                    {"A17": None}, {"A124": None}, {c + "124": None for c in "BCDEFGH"}):
        invoke("special", changes=changes, expected=6)
    invoke("standard", body=book("special", {}), expected=6)
    invoke("special", body=b"", expected=6)
    invoke("special", changes={"B2": ("s", "999999")}, expected=6)
    broken = io.BytesIO()
    with cli.ZipFile(broken, "w") as archive:
        archive.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="unknown-encoding"?><workbook/>')
    invoke("special", body=broken.getvalue(), expected=6)
    invoke("special", body="<title>Website unavailable - Reserve Bank of New Zealand - Te Pūtea Matua</title>".encode(), expected=6)
    invoke("special", final_url="https://www.rbnz.govt.nz/", expected=6)
    workbook = invoke("special")["meta"]["workbook_url"]
    invoke("special", final_url=workbook + "?download=1")
    invoke("special", final_url=workbook + "?page=2", expected=6)
    invoke("special", failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("special", failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke("special", failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
