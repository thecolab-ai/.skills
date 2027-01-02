"""Fixture checks (offline) and live probes for nz-local-school-leaver-destinations.

The fixture holds a few areas. Level sheets: 2015, 2016, 2024 and 2025. Provider sheets: 2015, 2024 and 2025."""
import copy

import offline
from offline import as_text, broken, call, load

SEARCH = (offline.FIXTURES / "search.html").read_bytes()
BOOK = load("leavers.json")
LEVEL, PROVIDER = "19. TLA by Qual Level", "20. TLA by Subsector"


def pages(book=BOOK, search=SEARCH):
    return lambda url: search if "/search/" in url else offline.workbook(book)


def edit(sheet, year, area, cells):
    book = copy.deepcopy(BOOK)
    next(row for row in book[sheet].values() if row.get("B") == year and row.get("C") == area).update(cells)
    return book


def level():
    result = call("level", "--area", "Timaru", pages=pages())
    assert [(r["value"], r.get("percent_of_leavers")) for r in result["results"]] == [(178, 27.8), (170, 26.5), (26, 4.1), (267, 41.7), (641, None)]
    assert {(r["year"], r["left_school"], r["area"]) for r in result["results"]} == {(2025, 2024, "Timaru District")}
    assert result["meta"]["latest_data"] == "2025 (people who left school in 2024)" and not result["meta"]["warnings"]
    assert "2025  Timaru District (district or city), Not enrolled in tertiary study: 267 (41.7%)" in as_text("level", "--area", "Timaru", pages=pages())
    assert call("level", pages=pages())["results"][-1]["value"] == 66270


def provider_year_is_put_right():
    # The source has these under 'Destination Year' 2024; the leavers are those of level year 2025.
    rows = call("provider", "--area", "Timaru", pages=pages())["results"]
    assert [r["value"] for r in rows] == [161, 123, 0, 33, 57, 641] and {(r["year"], r["left_school"]) for r in rows} == {(2025, 2024)}
    assert call("provider", "--year", "2015", pages=pages(), expect=2) and call("provider", "--year", "2026", pages=pages(), expect=2)
    # If a later edition puts the right year on the sheets, nothing is moved.
    book = copy.deepcopy(BOOK)
    for sheet in (PROVIDER, "17. Reg Council by Subsector"):
        for row in book[sheet].values():
            if isinstance(row.get("B"), float):
                row["B"] += 1
    assert [r["value"] for r in call("provider", "--area", "Timaru", "--year", "2025", pages=pages(book))["results"]] == [161, 123, 0, 33, 57, 641]


def areas():
    assert {r["area"] for r in call("level", "--area", "Auckland", pages=pages())["results"]} == {"Auckland"}
    assert call("provider", "--area", "Auckland", "--year", "2025", pages=pages())["results"][-1]["value"] == 20975
    assert call("level", "--area", "Auckland", "--year", "2015", pages=pages())["results"]  # 'Auckland- Total' in that year
    for asked, area in (("Taranaki", "Taranaki Region"), ("Otago", "Otago Region"), ("wellington city", "Wellington City"), ("Manurewa Local Board", "Manurewa")):
        assert {r["area"] for r in call("level", "--area", asked, pages=pages())["results"]} == {area}, asked
    small = call("level", "--area", "Carterton", pages=pages())
    assert small["results"][-1]["value"] == 8 and "fewer than 30" in small["meta"]["notes"][1]
    each = call("level", "--each", "regions", pages=pages())["results"]
    assert {r["area_type"] for r in each} == {"region"} and "Not Applicable" not in {r["area"] for r in each}
    assert len(call("areas", pages=pages())["results"]) == 12


def bad_input():
    for arguments in (("level", "--area", "Wellington"), ("level", "--area", "Nowhere"), ("level", "--area", ""), ("level", "--area", "Not Applicable"),
                      ("level", "--area", "Taranaki District"), ("level", "--each", "schools"), ("level", "--area", "Timaru", "--each", "regions"),
                      ("level", "--year", "2014"), ("level", "--year", "2030"), ("jobs",)):
        assert call(*arguments, pages=pages(), expect=2)["error"]["type"] == "invalid_input", arguments


def odd_cell_is_left_out():
    odd = call("level", "--area", "Timaru", pages=pages(edit(LEVEL, 2025.0, "Timaru District", {"F": "??"})))
    assert len(odd["results"]) == 4 and odd["meta"]["partial"] and odd["meta"]["skipped"]["count"] == 1
    odd = call("level", "--each", "councils", pages=pages(edit(LEVEL, 2025.0, "Timaru District", {"F": 17.0})))
    assert odd["meta"]["partial"] and "Timaru District" not in {r["area"] for r in odd["results"]} and len(odd["results"]) >= 20


def changed_source():
    assert call("provider", pages=pages(edit(PROVIDER, 2024.0, "All Leavers", {"N": 66000.0})), expect=6)
    renamed = copy.deepcopy(BOOK)
    next(row for row in renamed[LEVEL].values() if "D" in row and "achelors" in str(row["D"]))["D"] = "Degrees"
    assert call("level", pages=pages(renamed), expect=6)
    assert call("level", pages=lambda url: SEARCH if "/search/" in url else b"<html>maintenance</html>", expect=6)


def outages_and_editions():
    assert call("level", pages=broken(4), expect=4)["error"]["type"] == "blocked"
    assert call("level", pages=broken(5), expect=5)["error"]["type"] == "upstream_unavailable"
    result = call("level", pages=pages(search=b"<html></html>"))
    assert result["results"] and result["meta"]["edition_confirmed"] is False and result["meta"]["warnings"]


CHECKS = (level, provider_year_is_put_right, areas, bad_input, odd_cell_is_left_out, changed_source, outages_and_editions)


def _live_level(payload):
    assert [r["value"] for r in payload["results"]] == [178, 170, 26, 267, 641], payload["results"]


def _live_provider(payload):
    assert len({r["area"] for r in payload["results"]}) == 16 and all(r["left_school"] == r["year"] - 1 for r in payload["results"])


LIVE = ((("level", "--area", "Timaru", "--year", "2025"), _live_level), (("provider", "--each", "regions"), _live_provider))
