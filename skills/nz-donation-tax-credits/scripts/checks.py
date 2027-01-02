"""Fixture checks (offline) and live probes for nz-donation-tax-credits."""
import copy

import offline
from offline import as_text, broken, call, load

PAGE = (offline.FIXTURES / "page.html").read_bytes()
BOOK = load("donations.json")
MAIN, BANDS = "Tables-donation tax credits", "Tables-donation by categories"


def pages(book=BOOK, page=PAGE):
    return lambda url: offline.workbook(book) if ".xlsx" in url else page


def edit(sheet, label, cells):
    book = copy.deepcopy(BOOK)
    next(row for row in book[sheet].values() if row.get("A") == label or str(row.get("A", "")).startswith(str(label))).update(cells)
    return book


def totals():
    result = call("totals", pages=pages())
    assert [(r["measure"], r["value"], r["unit"]) for r in result["results"]] == [
        ("Claims", 350800, "claims"), ("Donated", 1085.4, "NZD million"), ("Credit paid", 357.5, "NZD million"), ("Average credit per claim", 1019, "NZD")]
    meta = result["meta"]
    assert meta["latest_data"] == "tax year ended 31 March 2025" and meta["extracted"] == "2026-08-17" and meta["released"] == "2026-09-01"
    assert meta["file_confirmed"] and "2025 is not complete" in meta["warnings"][0]
    old = call("totals", "--year", "2010", pages=pages())
    assert old["results"][1]["value"] is None and old["results"][1]["note"] and not old["meta"]["warnings"] and "sample" in old["meta"]["notes"][1]
    assert "2025  Donated: $1,085.4 million" in as_text("totals", pages=pages())
    # The table of totals is blank before 2020; the table by organisation in the same workbook has the amount from 2012.
    given = [r for r in call("totals", "--from", "2011", "--to", "2020", pages=pages())["results"] if r["measure"] == "Donated"]
    assert [r["value"] for r in given] == [None, 666.6, 678, 709.8, 730.8, 760.8, 789.3, 827.7, 865.5, 890.4]
    assert given[0]["note"] and not any("note" in r for r in given[1:])


def recipients():
    rows = call("recipients", pages=pages())["results"]
    assert [(r["recipient"], r["value"]) for r in rows] == [("all organisations", 1085.4), ("schools and kindergartens", 90.3),
                                                            ("religious organisations", 676), ("other donee organisations", 319.1)]
    assert [r["value"] for r in call("recipients", "--type", "schools", "--from", "2024", pages=pages())["results"]] == [85, 90.3]


def income():
    rows = call("income", "--type", "religious", pages=pages())["results"]
    assert len(rows) == 12 and rows[-1]["donor_taxable_income"] == "all incomes" and rows[-1]["value"] == 676
    assert (rows[0]["donor_taxable_income"], rows[0]["value"]) == ("$1,000-$20,000", 2.4) and rows[-2]["donor_taxable_income"] == "$200,000 and over"
    first = call("income", "--type", "schools", "--year", "2020", pages=pages())["results"]
    assert first[0]["value"] == 0.6 and first[-1]["value"] == 74.6


def payroll():
    result = call("payroll", pages=pages())
    assert [(r["value"], r["unit"]) for r in result["results"]] == [(1530, "employers"), (11020, "employees"), (6.6, "NZD million"), (2.2, "NZD million")]
    assert len(call("payroll", "--from", "2011", pages=pages())["results"]) == 60 and not result["meta"]["warnings"]


def bad_input():
    for arguments in (("totals", "--year", "2003"), ("totals", "--year", "2026"), ("income", "--year", "2019"), ("recipients", "--type", "sport"),
                      ("totals", "--type", "schools"), ("payroll", "--from", "2024", "--to", "2020"), ("totals", "--year", ""), ("claim",)):
        assert call(*arguments, pages=pages(), expect=2)["error"]["type"] == "invalid_input"


def odd_cell_is_left_out():
    odd = call("totals", pages=pages(edit(MAIN, "Number of claims", {"W": "tbc"})))
    assert len(odd["results"]) == 3 and odd["meta"]["partial"] and odd["meta"]["skipped"]["count"] == 1
    odd = call("income", "--type", "schools", pages=pages(edit(BANDS, "$20,000", {"Q": "?"})))
    assert len(odd["results"]) == 11 and odd["meta"]["partial"]


def changed_source():
    assert call("totals", pages=pages(edit(MAIN, "Number of claims", {"A": "Claims"})), expect=6)
    assert call("recipients", pages=pages(edit(MAIN, "Income tax year", {"C": "Education"})), expect=6)
    assert call("income", pages=pages(edit(BANDS, "$20,000", {"Q": 25})), expect=6)
    assert call("payroll", pages=pages(edit(MAIN, "Donation tax credits claimed via", {"A": "Other"})), expect=6)
    assert call("totals", pages=lambda url: b"<html>maintenance</html>" if ".xlsx" in url else PAGE, expect=6)


def outages_and_moved_files():
    assert call("totals", pages=broken(4), expect=4)["error"]["type"] == "blocked"
    assert call("totals", pages=broken(5), expect=5)["error"]["type"] == "upstream_unavailable"
    result = call("totals", pages=pages(page=b"<html></html>"))
    assert result["results"] and result["meta"]["file_confirmed"] is False and "Could not confirm" in result["meta"]["warnings"][0]
    asked = []

    def newer(url):
        asked.append(url)
        return pages(page=PAGE + PAGE.replace(b"/2026-", b"/2027-"))(url)
    assert call("totals", pages=newer)["results"] and "/2027-donation" in asked[1]


def year_and_provenance():
    import re
    command = "totals"
    assert call(command, "--year", "2024/1925", pages=pages(), expect=2)
    assert call(command, "--year", "2024/25", pages=pages())["results"]
    for stamp, day in ((b"20260926113000", "2026-09-26"), (b"20260927113000", "2026-09-28"), (b"20261301120000", None)):
        page = re.sub(rb"modified=\d+", b"modified=" + stamp, PAGE)
        assert call(command, pages=pages(page=page))["meta"].get("released") == day
    assert "https://www.ird.govt.nz/about-us/tax-statistics/licensing" in (offline.FIXTURES.parents[1] / "SKILL.md").read_text()


def damaged_tables():
    book = edit(MAIN, 2018, {"A": "2018"})
    assert len(call("payroll", "--from", "2011", pages=pages(book))["results"]) == 60
    book = copy.deepcopy(BOOK)
    book[MAIN]["54"]["A"] = "2025"
    assert call("recipients", pages=pages(book))["results"][0]["year_ended_march"] == 2025
    book[MAIN]["54"]["C"] = "?"
    assert call("recipients", "--type", "schools", pages=pages(book), expect=6)
    book = copy.deepcopy(BOOK)
    book[BANDS] = {"1": book[BANDS]["1"]}
    assert call("income", pages=pages(book), expect=6)
    book = edit(MAIN, "Data extracted", {"A": "Data extracted 31 February 2026"})
    assert "extracted" not in call("totals", pages=pages(book))["meta"]


CHECKS = (year_and_provenance, damaged_tables, totals, recipients, income, payroll, bad_input, odd_cell_is_left_out, changed_source, outages_and_moved_files)


def _live_totals(payload):
    values = {r["measure"]: r["value"] for r in payload["results"]}
    assert 900 < values["Donated"] < 1300 and 300000 < values["Claims"] < 450000 and values["Credit paid"] < values["Donated"], values


def _live_income(payload):
    values = [r["value"] for r in payload["results"]]
    assert len(values) >= 5 and abs(sum(values[:-1]) - values[-1]) < 0.6, values


LIVE = ((("totals", "--year", "2025"), _live_totals), (("income", "--type", "religious"), _live_income))
