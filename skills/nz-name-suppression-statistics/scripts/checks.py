"""Fixture checks (offline) and live probes for nz-name-suppression-statistics."""
import copy

import offline
from offline import as_text, broken, call, load

SEARCH = (offline.FIXTURES / "search.html").read_bytes()
BOOK = load("suppression.json")


def pages(book=BOOK, search=SEARCH):
    return lambda url: search if "/search/" in url else offline.workbook(book)


def edit(number, row, cells):
    book = copy.deepcopy(BOOK)
    sheet = next(rows for name, rows in book.items() if name.startswith(number))
    sheet[str(row)].update(cells)
    return book


def people():
    result = call("people", pages=pages())
    assert [(r["suppression_type"], r["value"], r["unit"]) for r in result["results"]] == [
        ("Total name suppression", 1815, "people"), ("Interim and final", 288, "people"), ("Interim only", 1430, "people"), ("Final only", 97, "people")]
    meta = result["meta"]
    assert meta["latest_data"] == "year ended 30 June 2025" and meta["released"] == "2025-09-16" and meta["edition_confirmed"]
    assert len(meta["warnings"]) == 1 and "15 September 2026" in meta["warnings"][0]
    assault = call("people", "--by", "offence", "--category", "assault", "--from", "2024", pages=pages())["results"]
    assert [(r["year_ended_june"], r["offence"], r["anzsoc_division"], r["value"]) for r in assault] == [(2024, "Assault", "02", 270), (2025, "Assault", "02", 281)]
    final = call("people", "--by", "outcome", "--type", "final only", pages=pages())["results"]
    assert [(r["outcome"], r["value"]) for r in final] == [("Convicted", 62), ("Other proved", 19), ("Not proved", 13), ("Other", 3), ("Total", 97)]
    assert call("people", "--by", "sentence", "--category", "imprisonment", pages=pages())["results"][0]["unit"] == "convicted people"
    assert "2025  Final only: 97 people" in as_text("people", pages=pages())


def demographics():
    rows = call("people", "--by", "demographics", pages=pages())["results"]
    assert (rows[0]["dimension"], rows[0]["group"], rows[0]["value"]) == ("all", "Total", 1815)
    values = {(r["dimension"], r["group"]): (r["value"], r["share_percent"]) for r in rows}
    assert values[("gender", "Unknown")] == (3, "<1") and values[("ethnicity", "Unknown")][0] == 344 and values[("ethnicity", "Māori")][0] == 433
    assert len(call("people", "--by", "demographics", "--category", "unknown", pages=pages())["results"]) == 2


def charges():
    rows = {r["suppression_type"]: (r["value"], r["share_percent"]) for r in call("charges", pages=pages())["results"]}
    assert rows["Total charges"] == (226317, 100) and rows["Youth Court"] == (10534, 5) and rows["Final only"] == (562, "<1")
    sexual = call("charges", "--by", "offence", "--category", "sexual offences", "--type", "all", pages=pages())["results"]
    assert sexual[0]["value"] == 3986 == sum(r["value"] for r in sexual[1:]) and len(sexual) == 4


def bad_input():
    for arguments in (("people", "--type", "permanent"), ("people", "--by", "offence", "--category", "treason"), ("people", "--category", "assault"),
                      ("charges", "--by", "sentence"), ("people", "--year", "2015"), ("people", "--year", "2026"), ("people", "--type", ""),
                      ("people", "--by", "name"), ("cases",)):
        assert call(*arguments, pages=pages(), expect=2)["error"]["type"] == "invalid_input"


def odd_cell_is_left_out():
    odd = call("people", "--by", "outcome", pages=pages(edit("2a", 10, {"L": "see note"})))
    assert len(odd["results"]) == 4 and odd["meta"]["partial"] and odd["meta"]["skipped"]["count"] == 1
    gap = call("people", "--by", "outcome", "--category", "other proved", pages=pages(edit("2a", 10, {"L": "-"})))["results"]
    assert gap[0]["value"] is None and gap[0]["note"]
    zero = call("people", "--by", "outcome", "--category", "other proved", pages=pages(edit("2a", 10, {"L": 0})))["results"]
    assert zero[0]["value"] == 0 and "note" not in zero[0]


def changed_source():
    assert call("people", pages=pages(edit("2a", 8, {"A": "Kind"})), expect=6)
    assert call("people", pages=pages(edit("2a", 7, {"C": "Percentage of people"})), expect=6)
    assert call("people", pages=pages(edit("2a", 14, {"A": "Temporary"})), expect=6)
    assert call("people", pages=lambda url: SEARCH if "/search/" in url else b"<html>maintenance</html>", expect=6)


def outages_and_editions():
    assert call("people", pages=broken(4), expect=4)["error"]["type"] == "blocked"
    assert call("people", pages=broken(5), expect=5)["error"]["type"] == "upstream_unavailable"
    result = call("people", pages=pages(search=b"<html></html>"))
    assert result["results"] and result["meta"]["edition_confirmed"] is False
    newer = SEARCH.replace(b"September 16, 2025", b"January 20, 2027")
    assert not any("15 September 2026" in w for w in call("people", pages=pages(search=newer))["meta"]["warnings"])


CHECKS = (people, demographics, charges, bad_input, odd_cell_is_left_out, changed_source, outages_and_editions)


def _live_people(payload):
    values = {r["suppression_type"]: r["value"] for r in payload["results"]}
    assert values["Total name suppression"] == 1815 == sum(values.values()) - 1815, values


def _live_charges(payload):
    assert payload["results"][0]["value"] == 3986, payload["results"]


LIVE = ((("people", "--year", "2025"), _live_people), (("charges", "--by", "offence", "--category", "sexual offences", "--year", "2025"), _live_charges))
