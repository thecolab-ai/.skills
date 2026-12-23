#!/usr/bin/env python3
"""Offline checks: the real CLI run against small trimmed source files."""
from __future__ import annotations

import io
import json
import pathlib
import sys
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

import cli
import support

FIXTURES = pathlib.Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def call(route, *argv: str) -> tuple[int, dict]:
    """Run a command with route(url) -> bytes in place of the network."""
    out = io.StringIO()
    with mock.patch.object(support.nzfetch, "fetch_bytes", side_effect=lambda url, **_: (route(url), "", url)), redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith("https://") and data["meta"]["retrieved_at"].endswith("Z")
    assert (code == 0) == ("error" not in data) and (code == 0 or data["results"] == []), data
    # The plain-text form must work, or fail, the same way.
    with mock.patch.object(support.nzfetch, "fetch_bytes", side_effect=lambda url, **_: (route(url), "", url)), \
            redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        assert cli.main(list(argv)) == code
    return code, data


def raises(error):
    def route(_url):
        raise error
    return route


def check_source_failures(*argv: str) -> None:
    """Blocked, missing, timed-out and web-page answers are errors, never an empty result."""
    fetch = support.nzfetch
    assert call(raises(fetch.Blocked("HTTP 403")), *argv)[0] == 4
    code, data = call(raises(fetch.RateLimited("HTTP 429", retry_after="60")), *argv)
    assert code == 4 and data["error"]["retry_after"] == "60"
    assert call(raises(fetch.FetchError("HTTP 404 from x")), *argv)[0] == 5
    assert call(raises(fetch.FetchError("network error: timed out")), *argv)[0] == 5
    assert call(lambda _: b"<html>maintenance</html>", *argv)[0] == 6
    assert call(lambda _: b"", *argv)[0] == 6


import zipfile
from datetime import date as real_date

LIVE_PROBES = [(["production"], 11), (["users", "--name", "Methanex", "--by", "year"], 3), (["storage"], 1), (["retailers"], 3)]
BOOKS = json.loads((FIXTURES / "workbooks.json").read_text(encoding="utf-8"))


def xlsx(sheets: dict) -> bytes:
    """A real .xlsx. Blank cells are left out, as the source does."""
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as book:
        tags = "".join(f'<sheet name="{name}" r:id="r{i}"/>' for i, name in enumerate(sheets))
        book.writestr("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>{tags}</sheets></workbook>')
        book.writestr("xl/_rels/workbook.xml.rels", "<Relationships>" + "".join(f'<Relationship Id="r{i}" Target="worksheets/s{i}.xml"/>' for i in range(len(sheets))) + "</Relationships>")
        for i, rows in enumerate(sheets.values()):
            body = ""
            for r, row in enumerate(rows, 1):
                body += f'<row r="{r}">' + "".join(f'<c r="{chr(65 + c)}{r}" t="inlineStr"><is><t>{v}</t></is></c>' for c, v in enumerate(row) if v != "") + "</row>"
            book.writestr(f"xl/worksheets/s{i}.xml", f'<worksheet xmlns="{main}"><sheetData>{body}</sheetData></worksheet>')
    return buffer.getvalue()


def source(edit=None):
    def route(url: str) -> bytes:
        sheets = json.loads(json.dumps(BOOKS[url.rsplit("/", 1)[-1]]))
        if edit:
            edit(sheets)
        return xlsx(sheets)
    return route


class Today(real_date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 22)


def run() -> None:
    with mock.patch.object(cli, "date", Today):
        checks()


def combined_flows() -> None:
    """A period's total comes from days when every listed name is known, never from averages of different days."""

    def gaps(blanks: dict[str, tuple[str, ...]], drop: str | None = None):
        def edit(sheets):
            for sheet in ("Prod_Cons", "Rep Major Users"):
                table = sheets.get(sheet, [])
                for row in table[1:]:
                    for name in blanks.get(row[0], ()):
                        if name in table[0]:
                            row[table[0].index(name)] = ""
                table[:] = [row for row in table if row[0] != drop]
        return source(edit)

    def december(route, *argv: str) -> tuple[dict, dict]:
        code, data = call(route, *argv, "--by", "month", "--from", "2026-12-18", "--to", "2026-12-20")
        assert code == 0, data
        return {r.get("field") or r["user"]: r for r in data["results"]}, data["meta"]

    def shape(row: dict) -> tuple:
        return row["average_terajoules_a_day"], row["total_terajoules"], row["days"], row["days_in_range"]

    # Each day's published total, for comparison: 18, 19 and 20 December.
    daily = [r["terajoules"] for r in call(source(), "production", "--from", "2026-12-18")[1]["results"] if r["field"].startswith("Total")]
    assert daily == [200.5, 201.1, 208.1], daily
    whole, meta = december(source(), "production")
    assert shape(whole["Total of listed fields"]) == (203.2, 610, 3, 3) and "warnings" not in meta, whole
    # Blank on different days: no day has every field, so there is no total at all.
    rows, meta = december(gaps({"46374": ("Maui",), "46375": ("Kupe",), "46376": ("Cheal",)}), "production")
    assert shape(rows["Total of listed fields"]) == (None, None, 0, 3), rows
    assert rows["Maui"]["days"] == rows["Kupe"]["days"] == 2 and any(w.startswith("INCOMPLETE: Total of listed fields") and "3 of 3" in w for w in meta["warnings"])
    # Two blanks that leave one shared day: that day's total, marked as one day of three.
    rows, meta = december(gaps({"46374": ("Maui",), "46375": ("Kupe",)}), "production")
    assert shape(rows["Total of listed fields"]) == (208.1, 208, 1, 3) and len(meta["warnings"]) == 3, (rows, meta)
    # A zero is a figure, not a gap.
    assert rows["Mokoia"]["days"] == 3 and rows["Mokoia"]["total_terajoules"] == 0, rows["Mokoia"]
    # A name blank all through leaves its own row and the total unknown.
    rows, _ = december(gaps({day: ("Maui",) for day in ("46374", "46375", "46376")}), "production")
    assert shape(rows["Maui"]) == shape(rows["Total of listed fields"]) == (None, None, 0, 3), rows
    # The same for users, across both sheets.
    rows, meta = december(gaps({"46374": ("Methanex Motunui",), "46375": ("Ballance",), "46376": ("Te Rapa",)}), "users")
    assert shape(rows["Total of users shown"]) == (None, None, 0, 3) and "use" not in rows["Total of users shown"], rows
    # A day the source leaves out altogether is stated too, by month and by day.
    rows, meta = december(gaps({}, drop="46375"), "production")
    assert shape(rows["Total of listed fields"])[2:] == (2, 3) and "no row for 1 day(s)" in meta["warnings"][0], (rows, meta)
    _, data = call(gaps({}, drop="46375"), "production", "--field", "maui", "--from", "2026-12-18")
    assert len(data["results"]) == 2 and "2026-12-19" in data["meta"]["warnings"][0], data
    _, data = call(gaps({}, drop="46376"), "production", "--field", "maui", "--from", "2026-12-18", "--to", "2026-12-31")
    assert len(data["meta"]["warnings"]) == 1 and "runs from" in data["meta"]["warnings"][0] and data["meta"]["latest_data"] == "2026-12-19", "days not published yet are said once"
    # Regression: a range running past the data was reported as fully covered.
    late, early = ("--from", "2026-12-18", "--to", "2026-12-31"), ("--from", "2017-12-01", "--to", "2018-12-31")
    for command, total in (("production", "Total of listed fields"), ("users", "Total of users shown")):
        for by, bounds, held in (("month", late, (3, 14)), ("year", late, (3, 14)), ("year", early, (1, 365))):
            _, data = call(source(), command, "--by", by, *bounds)
            row = next(r for r in data["results"] if total in r.values())
            assert (row["days"], row["days_in_range"]) == held, (command, by, bounds, row)
            assert "2018-01-01 to 2026-12-20" in data["meta"]["warnings"][0], data["meta"]
    _, data = call(source(), "production", "--field", "maui", "--by", "month", "--from", "2026-12-18", "--to", "2028-01-31")
    assert [r["period"] for r in data["results"]] == ["2026-12"], "months the source has not reached get no empty rows"
    assert "runs from" in call(source(), "storage", *late)[1]["meta"]["warnings"][0]
    assert "runs from" in call(source(), "retailers", "--to", "2027-12-31")[1]["meta"]["warnings"][0]
    assert not any("warnings" in call(source(), *argv)[1]["meta"] for argv in (["storage"], ["retailers"], ["storage", "--from", "2026-12-18"]))
    print("[PASS] combined totals use only days every name covers")


def checks() -> None:
    live = source()
    code, data = call(live, "production")
    rows = {r["field"]: r["terajoules"] for r in data["results"]}
    assert code == 0 and rows["Pohokura"] == 18.7 and rows["Total of listed fields"] == 208.1 and data["meta"]["latest_data"] == "2026-12-20", rows
    assert "not all NZ production" in data["meta"]["note"] and "stale_warning" not in data["meta"]
    code, data = call(live, "production", "--field", "kupe", "--by", "year")
    assert [(r["period"], r["days"], r["days_in_range"]) for r in data["results"] if r["days"]] == [("2018", 1, 365), ("2026", 3, 354)], "part years show how many days they hold"
    code, data = call(live, "users", "--name", "methanex")
    assert [r["terajoules"] for r in data["results"]] == [78.0, 0, 78.0] and data["results"][0]["use"] == "methanol"
    code, data = call(live, "users", "--name", "fonterra")
    assert data["results"] == [{"date": "2026-12-20", "user": "Fonterra (all sites)", "terajoules": 14.8, "use": "dairy"}]
    print("[PASS] field and user flows, totals and part years")

    code, data = call(live, "storage")
    assert [(r["date"], r["closing_tj"]) for r in data["results"]] == [("2026-12-20", 3935.2)]
    code, data = call(live, "storage", "--from", "2026-12-18", "--limit", "1")
    assert data["results"][0]["date"] == "2026-12-20" and data["meta"]["total"] == 3 and data["meta"]["complete"] is False
    code, data = call(live, "retailers")
    first = data["results"][0]
    assert (first["retailer"], first["net"], first["customers_nz"], first["share_percent"]) == ("Contact Energy", 134, 78526, 26.2), first
    code, data = call(live, "retailers", "--region", "wellington")
    assert {r["region"] for r in data["results"]} == {"Wellington"} and "customers_nz" not in data["results"][0]
    # Regression: months with no record for the chosen retailer were left out without a word.
    code, data = call(live, "retailers", "--retailer", "greymouth", "--from", "2026-10-01", "--to", "2026-11-30")
    meta = data["meta"]
    assert (code, len(data["results"]), meta["complete"], meta["retailer_months"]) == (0, 1, False, "2026-10 to 2026-10"), data
    assert "nothing for Greymouth Gas in 1 month(s)" in meta["warnings"][0] and "2026-11" in meta["warnings"][0], meta
    meta = call(live, "retailers", "--retailer", "contact", "--from", "2026-10-01", "--to", "2026-11-30")[1]["meta"]
    assert meta["complete"] is True and "warnings" not in meta, meta
    for argv, words in ((("--from", "2026-11-01"), "in that range for Greymouth Gas"), ((), "nothing for Greymouth Gas in 2026-11")):
        code, data = call(live, "retailers", "--retailer", "greymouth", *argv)
        assert code == 2 and words in data["error"]["message"], data
    # Regression: a day missing at the edge of the range asked for was not noticed.
    def without_the_19th(sheets):
        for table in sheets.values():
            table[:] = [row for row in table if "46375" not in row]

    for start, end in (("2026-12-19", "2026-12-20"), ("2026-12-18", "2026-12-19")):
        _, data = call(source(without_the_19th), "storage", "--from", start, "--to", end)
        assert len(data["results"]) == 1 and data["meta"]["complete"] is False and "2026-12-19" in data["meta"]["warnings"][0], data
    print("[PASS] storage, retailer switching and regional rows")

    def blank(sheets):
        if "Prod_Cons" in sheets:
            table = sheets["Prod_Cons"]
            next(row for row in table if row[0] == "46376")[table[0].index("Maui")] = ""
        if "Gains and Losses" in sheets:
            sheets["Gains and Losses"][1][2] = ""
        if "Query1" in sheets:
            table = sheets["Query1"]
            next(row for row in table if row[0] == "46375")[table[0].index("CLOSING_BALANCE_TJ")] = ""

    rows = {r["field"]: r["terajoules"] for r in call(source(blank), "production")[1]["results"]}
    assert rows["Maui"] is None and rows["McKee/Mangahewa"] == 60.0 and rows["Total of listed fields"] is None, "a blank must not shift columns or count as zero"
    assert any(r["lost"] is None and r["net"] is None for r in call(source(blank), "retailers")[1]["results"])
    # Regression: one empty national total stopped the whole answer, even for a region, which does not use it.
    def no_total(sheets):
        if "ACTC ICPs by Retailer" in sheets:
            table = sheets["ACTC ICPs by Retailer"]
            for row in table[1:]:
                row[table[0].index("Total ACTC ICPs")] = ""

    code, data = call(source(no_total), "retailers")
    assert code == 0 and data["results"][0]["customers_nz"] and all(r["share_percent"] is None for r in data["results"]), data
    assert data["meta"]["complete"] is False and "no total of customers for 2026-" in data["meta"]["warnings"][-1], data["meta"]
    region = call(live, "retailers", "--region", "wellington")[1]["results"]
    assert call(source(lambda sheets: sheets.pop("ACTC ICPs by Retailer", None)), "retailers", "--region", "wellington")[1]["results"] == region

    # Regression: empty storage and switching figures came back as null in an answer marked complete.
    _, data = call(source(blank), "storage", "--from", "2026-12-18")
    assert [r["closing_tj"] is None for r in data["results"]] == [False, True, False] and data["meta"]["complete"] is False, data
    assert "closing_tj: no figure in the source in 1 of 3 row(s), first 2026-12-19" in data["meta"]["warnings"][0], data["meta"]
    assert call(source(blank), "storage")[1]["meta"]["complete"] is True, "the newest day is whole"
    meta = call(source(blank), "retailers")[1]["meta"]
    assert meta["complete"] is False and "lost: no figure in the source in 1 of" in meta["warnings"][0], meta
    print("[PASS] blank cells stay unknown")
    combined_flows()

    for bad in (["production", "--field", "zz"], ["users", "--name", "zz"], ["production", "--from", "2030-01-01"], ["storage", "--from", "2026-12-20", "--to", "2026-12-01"],
                ["retailers", "--region", "Otago"], ["retailers", "--retailer", "zz"]):
        assert call(live, *bad)[0] == 2, bad

    def edit(change):
        def apply(sheets):
            change(next(iter(sheets.values())))
        return source(apply)

    assert call(edit(lambda t: t[0].__setitem__(1, "New field")), "production")[0] == 6
    assert call(edit(lambda t: t[0].append("Karewa")), "production")[0] == 6, "a new field must not be left out quietly"
    assert call(edit(lambda t: t[1].__setitem__(0, "20/12/2026")), "production")[0] == 6
    assert call(edit(lambda t: t[1].__setitem__(1, "n/a")), "production")[0] == 6
    assert call(edit(lambda t: t.__delitem__(slice(1, None))), "production")[0] == 6
    assert call(edit(lambda t: t.append(t[1])), "production")[0] == 6, "a repeated day"
    assert call(edit(lambda t: t.pop()), "users")[0] == 6, "the two user sheets must cover the same days"
    Today.today = classmethod(lambda cls: cls(2027, 3, 1))
    assert "stale_warning" in call(live, "production")[1]["meta"]
    check_source_failures("storage")
    print("[PASS] unknown names, changed sheets, stale and failed downloads")


if __name__ == "__main__":
    run()
