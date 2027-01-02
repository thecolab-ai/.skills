#!/usr/bin/env python3
"""Offline checks of the workbook layouts, dashes, notes, quarters and failures."""
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch
from xml.sax.saxutils import escape
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli  # noqa: E402
from checks import check_failures, contract, fixture, invoke  # noqa: E402

ROWS = json.loads(fixture("rows.json"))
QUARTER = cli.URL + "members-expense-disclosure-from-1-july-to-30-september-2026/"
OLD = cli.URL + "members-expense-disclosure-from-1-january-to-31-march-2016/"
BOOK = "https://www.parliament.nz/media/12341/disclosure-of-members-expenses-from-1-july-to-30-september-2026.xlsx"


def xlsx(rows):
    """The trimmed real rows as a workbook again."""
    main = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    body = ""
    for number, cells in rows:
        body += f'<row r="{number}">'
        for col, value in cells.items():
            ref = f"{chr(65 + int(col))}{number}"
            body += (f'<c r="{ref}"><v>{value}</v></c>' if isinstance(value, float) else
                     f'<c r="{ref}" t="inlineStr"><is><t>{escape(value)}</t></is></c>')
        body += "</row>"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("xl/workbook.xml", f'<workbook {main} xmlns:r="{rel}"><sheets><sheet name="ALL" r:id="a"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="a" Target="worksheets/sheet1.xml"/></Relationships>')
        archive.writestr("xl/worksheets/sheet1.xml", f"<worksheet {main}><sheetData>{body}</sheetData></worksheet>")
    return out.getvalue()


def site(rows=ROWS["2026-09"], **changed):
    return {cli.URL: fixture("index.html"), QUARTER: fixture("quarter.html"), BOOK: xlsx(rows)} | changed


def edited(number, col, value):
    rows = json.loads(json.dumps(ROWS["2026-09"]))
    next(cells for n, cells in rows if n == number)[str(col)] = value
    return rows


@patch.object(cli, "MIN_MEMBERS", 1)
def offline():
    regression()
    data = invoke(0, site(), "member", "Takuta Ferris")
    row, = data["results"]
    assert row["member"] == "Ferris, Tākuta" and row["party"] == "Independent"
    assert row["accommodation_wellington"] == 1087 and row["travel_domestic"] == 12762
    assert row["travel_international"] is None and row["parliamentary_service_total"] == 15766
    meta = data["meta"]
    assert meta["latest_data"] == "2026-09-30" and meta["published"] == "2026-11-24" and meta["updated"] == "2026-11-26"
    assert meta["source_url"] == BOOK and meta["currency"] == "NZD" and "Ministerial" in meta["notice"]
    row, = invoke(0, site(), "member", "foster")["results"]
    assert row["member"] == "Foster, Andy" and row["party"] == "NZ First"
    assert row["notes"] == ["4) Domestic travel total includes costs that relate to a previous quarter and processed in the current quarter."]
    row, = invoke(0, site(), "member", "Luxton")["results"]
    assert row["party"] == "ACT"  # the label is printed on the party's first row only
    row, = invoke(0, site(), "member", "McClure")["results"]
    assert row["inter_parliamentary_clerk"] == 26394 and row["parliamentary_service_total"] == 30319
    none = invoke(0, site(), "member", "nobody")
    assert none["results"] == [] and "were searched" in none["meta"]["notice"]
    parties = invoke(0, site(), "party")["results"]
    assert [p["party"] for p in parties] == ["ACT", "NZ First"] and parties[1]["parliamentary_service_total"] == 93195
    assert len(invoke(0, site(), "party", "act", "--members")["results"]) == 4
    assert "ACT, NZ First" in invoke(2, site(), "party", "Labour")["error"]["message"]
    invoke(2, site(), "party", "--members")
    total, = invoke(0, site(), "totals")["results"]
    assert total["parliamentary_service_total"] == 2242432 and total["inter_parliamentary_clerk"] == 197846
    assert len(total["notes"]) == 7

    old = {cli.URL: fixture("index.html"), OLD: fixture("quarter.html"), BOOK: xlsx(ROWS["2016-03"])}
    total = invoke(0, old, "totals", "--quarter", "2016-03")
    assert total["results"][0]["travel_air"] == 569330.91 and "travel_domestic" not in total["results"][0]
    assert total["results"][0]["notes"][0].startswith("1) Non-Wellington Accommodation")
    row, = invoke(0, old, "member", "Seymour", "--quarter", "2016-03")["results"]
    assert row["travel_surface"] == 654.5 and row["accommodation_wellington"] == 0

    # One unreadable amount costs that record only, unless it could be the answer.
    broken = site(edited(8, 8, "#REF!"))
    partial = invoke(0, broken, "party", "act", "--members")
    assert partial["meta"]["partial"] and "Chhour" in partial["meta"]["skipped"][0] and len(partial["results"]) == 3
    assert invoke(0, broken, "member", "Luxton")["results"]
    invoke(6, broken, "member", "Chhour")
    first = invoke(0, site(edited(7, 8, "#REF!")), "member", "Luxton")
    assert first["results"][0]["party"] == "ACT" and first["meta"]["partial"]
    credit, = invoke(0, site(edited(8, 8, "(1,250)")), "member", "Chhour")["results"]
    assert credit["travel_domestic"] == -1250
    for bad in (edited(4, 8, "Rail"), edited(3, 4, "Name"), edited(136, 3, "Sum"), ROWS["2026-09"][:4]):
        invoke(6, site(bad), "member", "Luxton")
    invoke(6, site(**{BOOK: b"not a workbook"}), "totals")
    invoke(6, site(**{QUARTER: fixture("quarter.html").replace(b".xlsx", b".zip")[:-20]}), "totals")
    pdf = {cli.URL: fixture("index.html"),
           cli.URL + "members-expense-disclosure-from-1-january-to-31-march-2013/": fixture("quarter.html").replace(b".xlsx", b".xls")}
    assert "no .xlsx" in invoke(2, pdf, "totals", "--quarter", "2013-03")["error"]["message"]

    listed = invoke(0, site(), "quarters")["results"]
    assert [q["quarter"] for q in listed] == ["2026-09", "2017-12", "2016-03", "2013-03", "2009-06"]
    assert listed[-1]["period_start"] == "2009-01-01" and listed[0]["listed_date"] == "2026-11-26"
    odd = {cli.URL: fixture("index.html").replace(b"30 September 2026", b"September 2026")}
    assert invoke(0, odd, "quarters")["meta"]["partial"]
    invoke(6, odd, "totals")
    invoke(6, {cli.URL: b"<html><body></body></html>"}, "quarters")
    invoke(6, {cli.URL: fixture("index.html")[:900]}, "quarters")
    invoke(2, site(), "totals", "--quarter", "2026-08")
    invoke(2, site(), "totals", "--quarter", "2027-03")
    invoke(2, site(), "member", " ")
    check_failures("totals")


def regression():
    with patch.object(cli, "MIN_MEMBERS", 1):
        for old, new in ((b"members-expense-disclosure-from-1-july", b"expenses-from-1-july"),
                         (b"30 September 2026", b"31 September 2026")):
            damaged = site(**{cli.URL: fixture("index.html").replace(old, new)})
            assert invoke(0, damaged, "quarters")["meta"]["partial"]
            invoke(6, damaged, "totals")
            invoke(6, damaged, "totals", "--quarter", "2026-09")
        invoke(6, site(ROWS["2016-03"]), "totals")
        assert invoke(0, site(edited(8, 8, "inf")), "party")["meta"]["partial"]


if __name__ == "__main__":
    raise SystemExit(contract(offline))
