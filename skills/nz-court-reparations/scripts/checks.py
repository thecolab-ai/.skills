"""Fixture checks (offline) and live probes for nz-court-reparations."""
import copy

import offline
from offline import as_text, broken, call, load

SEARCH = (offline.FIXTURES / "search.html").read_bytes()
BOOK = load("collections.json")
SHEET = "1.Closing outstanding balance"


def pages(book=BOOK, search=SEARCH):
    return lambda url: search if "/search/" in url else offline.workbook(book)


def edit(label, cells):
    book = copy.deepcopy(BOOK)
    next(row for row in book[SHEET].values() if str(row.get("A", "")).startswith(label)).update(cells)
    return book


def reparation():
    result = call("reparation", pages=pages())
    assert [(r["measure"], r["value"], r["unit"], r.get("as_at")) for r in result["results"]] == [
        ("Reparation still owed", 104626233.74, "NZD", "2025-06-30"), ("Reparation received", 23310901.06, "NZD", None)]
    meta = result["meta"]
    assert meta["latest_data"] == "year ended 30 June 2025" and meta["released"] == "2025-09-16" and meta["edition_confirmed"]
    assert len(meta["warnings"]) == 1 and "15 September 2026" in meta["warnings"][0]
    assert len(call("reparation", "--from", "2016", pages=pages())["results"]) == 20
    text = as_text("reparation", pages=pages())
    assert "Reparation still owed on 30 June 2025: $104,626,233.74" in text and "Reparation received in the year ended June 2025: $23,310,901.06" in text


def collections():
    rows = {r["measure"]: (r["value"], r["kind"]) for r in call("collections", pages=pages())["results"]}
    assert rows["Fines, fees and reparation still owed"] == (561245058.71, "balance") and len(rows) == 4
    assert rows["Fines, fees and reparation newly imposed"] == (266974189.31, "during the year")
    assert call("collections", "--year", "2015/16", pages=pages())["results"][-1]["value"] == 593180236.92


def bad_input():
    for arguments in (("reparation", "--year", "2015"), ("reparation", "--year", "2026"), ("collections", "--year", "last"),
                      ("collections", "--from", "2024", "--to", "2020"), ("collections", "--year", ""), ("fines",)):
        assert call(*arguments, pages=pages(), expect=2)["error"]["type"] == "invalid_input"


def odd_cell_is_left_out():
    odd = call("reparation", pages=pages(edit("Reparation receipts", {"K": "see note"})))
    assert len(odd["results"]) == 1 and odd["meta"]["partial"] and odd["meta"]["skipped"]["count"] == 1
    gap = call("reparation", pages=pages(edit("Reparation receipts", {"K": "-"})))["results"]
    assert gap[1]["value"] is None and gap[1]["note"]


def changed_source():
    assert call("reparation", pages=pages(edit("Reparation outstanding", {"A": "Reparation"})), expect=6)
    # The unit or the date has changed: millions instead of dollars, or another year in the text.
    assert call("collections", pages=pages(edit("Closing outstanding balance", {"K": 561.2})), expect=6)
    assert call("collections", pages=pages(edit("Example", {"A": "As at 30 June 2026, the closing outstanding balance for the Collections Unit was $561.2 million."})), expect=6)
    silent = call("collections", pages=pages(edit("Example", {"A": "No example."})))
    assert len(silent["results"]) == 4 and any("could not be confirmed" in w for w in silent["meta"]["warnings"])
    assert call("reparation", pages=lambda url: SEARCH if "/search/" in url else b"<html>maintenance</html>", expect=6)


def outages_and_editions():
    assert call("reparation", pages=broken(4), expect=4)["error"]["type"] == "blocked"
    assert call("reparation", pages=broken(5), expect=5)["error"]["type"] == "upstream_unavailable"
    result = call("reparation", pages=pages(search=b"<html></html>"))
    assert result["results"] and result["meta"]["edition_confirmed"] is False
    newer = SEARCH.replace(b"September 16, 2025", b"January 20, 2027")
    assert not any("15 September 2026" in w for w in call("reparation", pages=pages(search=newer))["meta"]["warnings"])


CHECKS = (reparation, collections, bad_input, odd_cell_is_left_out, changed_source, outages_and_editions)


def _live_reparation(payload):
    assert [r["value"] for r in payload["results"]] == [104626233.74, 23310901.06], payload["results"]


def _live_collections(payload):
    assert len(payload["results"]) == 40 and all(r["value"] > 1e8 for r in payload["results"])


LIVE = ((("reparation", "--year", "2025"), _live_reparation), (("collections", "--from", "2016", "--to", "2025"), _live_collections))
