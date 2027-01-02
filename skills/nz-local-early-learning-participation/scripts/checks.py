"""Fixture checks (offline) and live probes for nz-local-early-learning-participation."""
import copy

import offline
from offline import as_text, broken, call, load

SEARCH = (offline.FIXTURES / "search.html").read_bytes()
BOOK = load("ece.json")
SHEET = "Territorial Authority - Board"


def pages(book=BOOK, search=SEARCH):
    return lambda url: search if "/search/" in url else offline.workbook(book)


def edit(label, cells, sheet=SHEET):
    book = copy.deepcopy(BOOK)
    next(row for row in book[sheet].values() if row.get("B") == label).update(cells)
    return book


def one(area, *more):
    result = call("enrolments", "--area", area, *more, pages=pages())["results"][0]
    return result["area"], result["area_type"], result["value"]


def areas():
    result = call("enrolments", "--area", "timaru", pages=pages())
    assert result["results"][0]["value"] == 1528 and result["results"][0]["unit"] == "enrolments"
    meta = result["meta"]
    assert meta["latest_data"] == "census week in June 2025" and meta["released"] == "2025-12" and meta["edition_confirmed"]
    assert call("enrolments", pages=pages())["results"][0]["value"] == 193525
    assert one("Manurewa Local Board") == ("Manurewa", "Auckland local board", 3998)
    assert one("Auckland")[1:] == ("district or city", 66773) and one("Auckland Region")[1] == "region"
    assert one("Gore")[0] == "Gore" and one("Wellington City")[0] == "Wellington City Council" and one("Queenstown-Lakes District")[0] == "Queenstown"
    assert one("Gisborne Region") == ("Gisborne Region", "region", 1980)
    # A part is not the whole: this must not answer with South Taranaki District.
    assert one("Taranaki")[0] == "Taranaki Region"
    assert [r["area"] for r in call("enrolments", "--each", "local-boards", pages=pages())["results"]] == ["Devonport-Takapuna", "Manurewa"]
    assert "2025  Timaru (district or city): 1,528" in as_text("enrolments", "--area", "Timaru", pages=pages())
    assert not any("Unknown" in r["area"] for r in call("areas", pages=pages())["results"])


def series_break():
    across = call("enrolments", "--area", "Timaru", "--from", "2013", "--to", "2014", pages=pages())
    assert any("changed in 2014" in w for w in across["meta"]["warnings"]) and across["results"][0]["basis"] != across["results"][1]["basis"]
    # Only about 40 percent of services filed attendances in 2014, so that year is not "mostly attendance".
    assert "mostly" not in across["results"][1]["basis"] and "on paper" in across["results"][1]["basis"]
    assert any("40 percent" in w for w in across["meta"]["warnings"])
    assert not any("changed in 2014" in w for w in call("enrolments", "--from", "2024", pages=pages())["meta"]["warnings"])


def bad_input():
    for arguments in (("enrolments", "--area", "Narnia"), ("enrolments", "--area", ""), ("enrolments", "--area", "Gisborne"),
                      ("enrolments", "--area", "Timaru", "--each", "regions"), ("enrolments", "--year", "1999"), ("enrolments", "--year", "2026"),
                      ("enrolments", "--area", "Taranaki Region", "--year", "next"), ("enrolments", "--each", "suburbs"), ("services",)):
        assert call(*arguments, pages=pages(), expect=2)["error"]["type"] == "invalid_input", arguments
    message = call("enrolments", "--area", "Gisborne", pages=pages(), expect=2)["error"]["message"]
    assert "Gisborne District; Gisborne Region" in message


def odd_cell_is_left_out():
    odd = call("enrolments", "--each", "councils", pages=pages(edit("Timaru", {"AB": "see note"})))
    assert odd["results"] and odd["meta"]["partial"] and odd["meta"]["skipped"]["count"] == 1
    gap = call("enrolments", "--area", "Timaru", pages=pages(edit("Timaru", {"AB": "."})))["results"][0]
    assert gap["value"] is None and gap["note"]


def changed_source():
    assert call("enrolments", pages=pages(edit("Territorial Authority", {c: "x" for c in "CDEFGHPQ"})), expect=6)
    assert call("enrolments", pages=pages(edit("Total", {"B": "Sum"})), expect=6)
    assert call("enrolments", pages=pages(edit("Timaru", {"B": "Gisborne District"})), expect=6)
    assert call("enrolments", pages=lambda url: SEARCH if "/search/" in url else b"<html>maintenance</html>", expect=6)


def outages_and_editions():
    assert call("enrolments", pages=broken(4), expect=4)["error"]["type"] == "blocked"
    assert call("enrolments", pages=broken(5), expect=5)["error"]["type"] == "upstream_unavailable"
    result = call("enrolments", pages=pages(search=b"<html></html>"))
    assert result["results"] and result["meta"]["edition_confirmed"] is False


CHECKS = (areas, series_break, bad_input, odd_cell_is_left_out, changed_source, outages_and_editions)


def _live_area(payload):
    assert payload["results"][0]["value"] == 1528, payload["results"]


def _live_boards(payload):
    values = {r["area"]: r["value"] for r in payload["results"]}
    assert len(values) == 21 and values["Manurewa"] == 3998 and values["Whau"] == 2902, values


LIVE = ((("enrolments", "--area", "Timaru", "--year", "2025"), _live_area), (("enrolments", "--each", "local-boards", "--year", "2025"), _live_boards))
