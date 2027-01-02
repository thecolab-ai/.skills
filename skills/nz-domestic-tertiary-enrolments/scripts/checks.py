"""Fixture checks (offline) and live probes for nz-domestic-tertiary-enrolments."""
import copy

import offline
from offline import as_text, broken, call, load

SEARCH = (offline.FIXTURES / "search.html").read_bytes()
BOOK = load("enrolments.json")
MAIN, ETHNIC = "ENR.35", "ENR.36"


def pages(book=BOOK, search=SEARCH):
    return lambda url: search if "/search/" in url else offline.workbook(book)


def edit(sheet, row, cells):
    book = copy.deepcopy(BOOK)
    book[sheet][str(row)].update(cells)
    return book


def first_row(sheet, provider):
    return min(int(n) for n, cells in BOOK[sheet].items() if cells.get("C") == provider)


def by_level():
    result = call("enrolments", "--provider", "university of auckland", pages=pages())
    values = {(r["qualification"], r.get("nzqf_level")): r["value"] for r in result["results"]}
    assert values[("Bachelors degrees", "7")] == 21745 and values[("Total people", None)] == 37460 and len(values) == 11
    assert all(r["year"] == 2025 and r["unit"] == "domestic students" for r in result["results"])
    assert result["meta"]["latest_data"] == "calendar year 2025" and result["meta"]["released"] == "2026-03"
    assert result["meta"]["edition_confirmed"] and "partial" not in result["meta"]
    trend = call("enrolments", "--provider", "UoA", "--level", "bachelor's", "--from", "2024", pages=pages())["results"]
    assert [(r["year"], r["value"]) for r in trend] == [(2024, 21115), (2025, 21745)]
    assert call("enrolments", "--level", "total", pages=pages())["results"][0]["provider"] == "All providers"
    assert "2025  University of Auckland, Bachelors degrees (level 7): 21,745" in as_text(
        "enrolments", "--provider", "UoA", "--level", "bachelors", pages=pages())


def subsectors():
    result = call("enrolments", "--subsector", "polytechnics", "--level", "total", pages=pages())["results"]
    assert [r["provider"] for r in result] == ["Unitec New Zealand", "Ara Institute of Canterbury", "Toi Ohomai Institute of Technology"]
    names = [r["provider"] for r in call("providers", pages=pages())["results"]]
    assert names[0] == "University of Auckland" and names[-1] == "All providers"
    # The totals leave some private providers out, and the source says so under its table.
    assert any("Private training" in note and "only if" in note for note in call("enrolments", pages=pages())["meta"]["notes"])


def ethnic_groups():
    asian = call("ethnicity", "--provider", "UoA", "--group", "Asian", "--level", "bachelors", pages=pages())["results"]
    assert [(r["ethnic_group"], r["value"]) for r in asian] == [("Asian", 9760)]
    # Hidden cells under this merged block still say "Tai Poutini Polytechnic".
    assert any(cells.get("C") == "Tai Poutini Polytechnic" for cells in BOOK[ETHNIC].values())
    toi = call("ethnicity", "--provider", "Toi Ohomai", "--level", "total", pages=pages())["results"]
    assert [r["ethnic_group"] for r in toi] == ["European", "Māori", "Pacific Peoples", "Asian", "Other", "Total"]
    assert toi[1]["value"] == 2350 and toi[1]["provider"] == "Toi Ohomai Institute of Technology"
    assert call("ethnicity", "--provider", "Tai Poutini", pages=pages(), expect=2)


def bad_input():
    for arguments in (("enrolments", "--provider", "Harvard"), ("enrolments", "--provider", ""), ("enrolments", "--level", "certificates"),
                      ("enrolments", "--subsector", "schools"), ("enrolments", "--provider", "UoA", "--subsector", "universities"),
                      ("enrolments", "--year", "2015"), ("enrolments", "--year", "2027"), ("enrolments", "--from", "2025", "--to", "2024"),
                      ("ethnicity", "--group", "Martian"), ("unknown",)):
        assert call(*arguments, pages=pages(), expect=2)["error"]["type"] == "invalid_input"


def odd_cell_is_left_out():
    row = first_row(MAIN, "University of Auckland") + 19  # Domestic, 2025
    assert BOOK[MAIN][str(row)]["K"] == 21745
    odd = call("enrolments", "--provider", "UoA", pages=pages(edit(MAIN, row, {"K": "see note"})))
    assert len(odd["results"]) == 10 and odd["meta"]["partial"] and odd["meta"]["skipped"]["count"] == 1
    gap = call("enrolments", "--provider", "UoA", "--level", "bachelors", pages=pages(edit(MAIN, row, {"K": ".."})))["results"]
    assert gap[0]["value"] is None and gap[0]["note"]


def changed_source():
    assert call("enrolments", pages=pages(edit(MAIN, 3, {"C": "Institution"})), expect=6)
    assert call("enrolments", pages=pages(edit(MAIN, 3, {"K": "Degrees"})), expect=6)
    # Ethnic group rows that do not match the provider's own total are not given.
    row = first_row(ETHNIC, "Toi Ohomai Institute of Technology")
    assert "do not agree" in call("ethnicity", "--provider", "Toi Ohomai", pages=pages(edit(ETHNIC, row + 59, {"P": 5})), expect=6)["error"]["message"]
    assert call("ethnicity", "--provider", "Toi Ohomai", pages=pages(edit(ETHNIC, row, {"C": "Ara Institute of Canterbury"})), expect=6)
    assert call("enrolments", pages=lambda url: SEARCH if "/search/" in url else b"<html>maintenance</html>", expect=6)


def outages_and_editions():
    assert call("enrolments", pages=broken(4), expect=4)["error"]["type"] == "blocked"
    assert call("enrolments", pages=broken(5), expect=5)["error"]["type"] == "upstream_unavailable"
    result = call("enrolments", pages=pages(search=b"<html></html>"))
    assert result["results"] and result["meta"]["edition_confirmed"] is False and "Could not confirm" in result["meta"]["warnings"][0]


CHECKS = (by_level, subsectors, ethnic_groups, bad_input, odd_cell_is_left_out, changed_source, outages_and_editions)


def _live_level(payload):
    values = {r["year"]: r["value"] for r in payload["results"]}
    assert 20000 < values[2025] < 24000, values


def _live_ethnic(payload):
    groups = {r["ethnic_group"]: r["value"] for r in payload["results"]}
    assert groups["Total"] > groups["Māori"] > 0 and len(groups) >= 6, groups


LIVE = ((("enrolments", "--provider", "University of Auckland", "--level", "bachelors", "--from", "2025"), _live_level),
        (("ethnicity", "--provider", "Toi Ohomai", "--level", "total"), _live_ethnic))
