"""Fixture checks (offline) and live probes for nz-trust-income."""
import copy

import offline
from offline import as_text, broken, call, load

COMMAND = "returns"
PAGE = (offline.FIXTURES / "page.html").read_bytes()
BOOK = load("trusts.json")
SHEET = "Table - Trust and estates "


def pages(book=BOOK, page=PAGE):
    return lambda url: offline.workbook(book) if ".xlsx" in url else page


def edit(label, cells):
    book = copy.deepcopy(BOOK)
    next(row for row in book[SHEET].values() if row.get("A") == label).update(cells)
    return book


def returns():
    result = call("returns", pages=pages())
    assert [(r["measure"], r["value"], r["unit"]) for r in result["results"]] == [
        ("Returns filed", 233000, "returns"), ("Nil income or a loss", 67200, "returns"), ("Positive income", 165800, "returns")]
    meta = result["meta"]
    assert meta["latest_data"] == "tax year ended 31 March 2025" and meta["released"] == "2026-08-25" and not meta["warnings"]
    assert "New in this release: 2025." in meta["notes"]


def income():
    rows = call("income", pages=pages())["results"]
    assert [r["value"] for r in rows] == [14524.7, 6108.7, 3843.3, 1872.4, 947.3, 1753] and {r["unit"] for r in rows} == {"NZD million"}
    old = call("income", "--from", "2019", "--to", "2020", pages=pages())
    rent = [r for r in old["results"] if r["measure"] == "Residential rent"]
    assert rent[0]["value"] is None and rent[0]["note"] and rent[1]["value"] > 0
    assert any("does not compare across 2020" in n for n in old["meta"]["notes"])
    assert any("far above" in n for n in call("income", "--year", "2024", pages=pages())["meta"]["notes"])


def allocation():
    rows = call("allocation", pages=pages())["results"]
    assert [(r["value"], r["unit"]) for r in rows] == [(7869.4, "NZD million"), (6655.3, "NZD million"), (54, "percent"), (46, "percent")]
    assert "2025  Trustee income: $6,655.3 million" in as_text("allocation", pages=pages())
    assert len(call("allocation", "--from", "2001", pages=pages())["results"]) == 100


def bad_input():
    for arguments in (("returns", "--year", "2000"), ("returns", "--year", "2026"), ("income", "--year", "last"), ("income", "--from", "2024", "--to", "2020"),
                      ("allocation", "--year", ""), ("trustees",)):
        assert call(*arguments, pages=pages(), expect=2)["error"]["type"] == "invalid_input"


def odd_cell_is_left_out():
    odd = call("income", pages=pages(edit(2025.0, {"G": "see note"})))
    assert len(odd["results"]) == 5 and odd["meta"]["partial"] and odd["meta"]["skipped"]["count"] == 1


def changed_source():
    assert call("income", pages=pages(edit(2025.0, {"G": 3843300.0})), expect=6)
    assert call("allocation", pages=pages(edit(2025.0, {"M": 54.0})), expect=6)
    assert call("returns", pages=pages(edit("Ended", {"C": "Other"})), expect=6)
    assert call("returns", pages=pages(edit("Tax year", {"A": "Year"})), expect=6)


def outages_and_moved_files():
    assert call(COMMAND, pages=broken(4), expect=4)["error"]["type"] == "blocked"
    assert call(COMMAND, pages=broken(5), expect=5)["error"]["type"] == "upstream_unavailable"
    assert call(COMMAND, pages=lambda url: b"<html>maintenance</html>" if ".xlsx" in url else PAGE, expect=6)
    result = call(COMMAND, pages=pages(page=b"<html></html>"))
    assert result["results"] and result["meta"]["file_confirmed"] is False and "Could not confirm" in result["meta"]["warnings"][0]


def year_and_provenance():
    import re
    command = "returns"
    assert call(command, "--year", "2024/1925", pages=pages(), expect=2)
    assert call(command, "--year", "2024/25", pages=pages())["results"]
    for stamp, day in ((b"20260926113000", "2026-09-26"), (b"20260927113000", "2026-09-28"), (b"20261301120000", None)):
        page = re.sub(rb"modified=\d+", b"modified=" + stamp, PAGE)
        assert call(command, pages=pages(page=page))["meta"].get("released") == day
    assert "https://www.ird.govt.nz/about-us/tax-statistics/licensing" in (offline.FIXTURES.parents[1] / "SKILL.md").read_text()


def damaged_tables():
    book = copy.deepcopy(BOOK)
    del book[SHEET]["10"]["B"]
    rows = call("returns", "--year", "2001", pages=pages(book))["results"]
    assert rows[0]["value"] is None and rows[1]["value"] == 60600
    for label in (2024, "2025*"):
        assert call("returns", pages=pages(edit(2025, {"A": label})), expect=6)
    assert call("returns", pages=pages(edit(2025, dict.fromkeys("BCD", "?"))), expect=6)
    book[SHEET]["4"]["E"] = "Amount ($thousand)"
    assert call("income", pages=pages(book), expect=6)
    notes = call("income", "--year", "2024", pages=pages())["meta"]["notes"]
    assert any("residential property deduction rules" in n for n in notes)
    assert any("non-estate" in n and "$10,000" in n for n in notes)


CHECKS = (year_and_provenance, damaged_tables, returns, income, allocation, bad_input, odd_cell_is_left_out, changed_source, outages_and_moved_files)


def _live_returns(payload):
    filed, loss, positive = (r["value"] for r in payload["results"])
    assert abs(loss + positive - filed) <= 200 and 180000 < filed < 300000


def _live_allocation(payload):
    values = {r["measure"]: r["value"] for r in payload["results"]}
    assert values["Beneficiary share"] + values["Trustee share"] == 100 and values["Trustee income"] > 1000, values


LIVE = ((("returns",), _live_returns), (("allocation", "--year", "2025"), _live_allocation))
