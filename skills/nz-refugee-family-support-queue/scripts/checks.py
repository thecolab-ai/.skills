"""Fixture checks (offline) and live probes for nz-refugee-family-support-queue."""
import copy

import offline
from offline import as_text, broken, call, load

SEARCH = (offline.FIXTURES / "search.html").read_bytes()
PACK = load("pack.json")
ROWS = PACK["Sheet1"]


def pages(pack=PACK, search=SEARCH):
    return lambda url: search if "/search/" in url else offline.workbook(pack)


def edit(row, cells):
    pack = copy.deepcopy(PACK)
    pack["Sheet1"][str(row)].update(cells)
    return pack


UNDECIDED = next(int(n) for n, cells in ROWS.items() if str(cells.get("A", "")).startswith("Undecided"))
ARRIVALS_TOTAL = UNDECIDED - 2


def queue():
    result = call("queue", pages=pages())
    assert [(r["tier"], r["cases"], r["people"]) for r in result["results"]] == [
        ("Tier One", 12, 61), ("Tier Two", 332, 1472), ("Both tiers", 344, 1533),
        ("Tier One", 159, 542), ("Tier Two", 50, 175), ("Both tiers", 209, 717)]
    assert {r["as_at"] for r in result["results"]} == {"2026-06-30"} and "registration" in result["results"][0]["stage"]
    meta = result["meta"]
    assert meta["latest_data"] == "snapshot on 30 June 2026" and meta["edition_confirmed"] and "not a waiting time" in meta["notes"][0]
    assert meta["source_url"] == "https://figure.nz/table/AlKLBJqU2Y5YHSlJ"
    assert "registration, not yet decided, Tier Two: 332 covering 1,472 people" in as_text("queue", pages=pages())


def activity():
    rows = call("activity", pages=pages())["results"]
    assert [(r["tier"], r["cases"], r["people"]) for r in rows] == [
        ("Tier One", 182, 688), ("Tier Two", 411, 1743), ("Both tiers", 593, 2431), ("Tier One", 148, 535), ("Tier Two", 17, 68), ("Both tiers", 165, 603)]
    quiet = call("activity", "--step", "invited", "--tier", "two", "--from", "2024", "--to", "2025", pages=pages())["results"]
    assert [(r["year_ended_june"], r["cases"], r["people"]) for r in quiet] == [(2024, 0, 0), (2025, 0, 0)]


def arrivals():
    rows = call("arrivals", pages=pages())["results"]
    assert rows[-1]["nationality"] == "Total" and rows[-1]["value"] == 640 and all(r["value"] is not None for r in rows)
    laos = call("arrivals", "--nationality", "laos", pages=pages())["results"]
    assert laos[0]["value"] is None and "fewer than five" in laos[0]["note"]


def bad_input():
    for arguments in (("activity", "--tier", "three"), ("activity", "--year", "2015"), ("arrivals", "--nationality", "Atlantis"),
                      ("arrivals", "--year", "2027"), ("queue", "--year", "2025"), ("activity", "--step", "waiting"), ("wait",)):
        assert call(*arguments, pages=pages(), expect=2)["error"]["type"] == "invalid_input"


def odd_cell_is_left_out():
    odd = call("queue", pages=pages(edit(UNDECIDED + 2, {"B": "about 12"})))
    assert len(odd["results"]) == 5 and odd["meta"]["partial"] and odd["meta"]["skipped"]["count"] == 1
    row = next(int(n) for n, cells in ROWS.items() if cells.get("L") == 411)
    odd = call("activity", pages=pages(edit(row, {"L": "?"})))
    assert odd["meta"]["partial"] and "cases" not in odd["results"][1] and odd["results"][1]["people"] == 1743
    odd = call("activity", pages=pages(edit(row, {"A": "Families"})))
    assert odd["meta"]["partial"] and len(odd["results"]) == 6


def changed_source():
    assert call("queue", pages=pages(edit(UNDECIDED + 1, {"D": "Families"})), expect=6)
    assert call("queue", pages=pages(edit(UNDECIDED + 4, {"B": 999})), expect=6)
    assert call("queue", pages=pages(edit(UNDECIDED, {"A": "Something else"})), expect=6)
    assert call("queue", pages=pages(edit(6, {"A": "Statistics"})), expect=6)
    assert call("arrivals", pages=pages(edit(ARRIVALS_TOTAL, {"A": "All"})), expect=6)
    assert call("queue", pages=lambda url: SEARCH if "/search/" in url else b"<html>maintenance</html>", expect=6)


def outages_and_editions():
    assert call("queue", pages=broken(4), expect=4)["error"]["type"] == "blocked"
    assert call("queue", pages=broken(5), expect=5)["error"]["type"] == "upstream_unavailable"
    result = call("queue", pages=pages(search=b"<html></html>"))
    assert result["results"] and result["meta"]["edition_confirmed"] is False
    old = call("queue", pages=pages(edit(6, {"A": "Current to 30 June 2024"})))
    assert "A later release is due" in old["meta"]["warnings"][0]


CHECKS = (queue, activity, arrivals, bad_input, odd_cell_is_left_out, changed_source, outages_and_editions)


def _live_queue(payload):
    rows = payload["results"]
    assert len(rows) == 6 and rows[2]["cases"] == rows[0]["cases"] + rows[1]["cases"] and rows[2]["people"] > 0, rows


def _live_arrivals(payload):
    assert payload["results"][-1] == {"year_ended_june": 2026, "nationality": "Total", "value": 640, "unit": "people arrived"}


LIVE = ((("queue",), _live_queue), (("arrivals", "--year", "2026"), _live_arrivals))
