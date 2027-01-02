"""Fixture checks (offline) and live probes for nz-refugee-claims."""
import copy

import offline
from offline import as_text, broken, call, load

SEARCH = (offline.FIXTURES / "search.html").read_bytes()
PACK = load("pack.json")


def pages(pack=PACK, search=SEARCH):
    return lambda url: search if "/search/" in url else offline.workbook(pack)


def edit(row, cells):
    pack = copy.deepcopy(PACK)
    pack["Sheet1"][str(row)].update(cells)
    return pack


def row_of(label, after):
    rows = PACK["Sheet1"]
    start = next(int(n) for n, cells in rows.items() if cells.get("A") == after)
    return next(int(n) for n, cells in rows.items() if int(n) > start and cells.get("A") == label)


OVERVIEW = "Refugee and Protection Claims and Decisions by Financial Year"
CLAIMS = "Refugee and Protection Claims by Nationality"


def overview():
    result = call("claims", pages=pages())
    assert [(r["year_ended_june"], r["value"], r["unit"]) for r in result["results"]] == [
        (2026, 2123, "claims"), (2026, 1655, "claims"), (2026, 1263, "claims"), (2026, 392, "claims"), (2026, 23.7, "percent of decisions")]
    assert result["meta"]["latest_data"] == "year ended 30 June 2026" and result["meta"]["released"] == "2026-06"
    assert result["meta"]["edition_confirmed"] and "partial" not in result["meta"]
    assert result["meta"]["source_url"] == "https://figure.nz/table/tFcbPdhfrCfVpfdN"
    first = call("claims", "--year", "2015-16", pages=pages())["results"]
    assert first[0]["value"] == 339 and first[-1]["value"] == 35.4
    assert len(call("claims", "--from", "2024/25", pages=pages())["results"]) == 10
    assert "Approval rate: 23.7 percent of decisions" in as_text("claims", pages=pages())


def nationalities():
    result = call("nationality", "--kind", "claims", pages=pages())
    names = [r["nationality"] for r in result["results"]]
    assert names[-2:] == ["Other", "Total"] and result["results"][-1]["value"] == 2123
    assert all(r["value"] is not None for r in result["results"]) and "not listed" in result["meta"]["notes"][-1]
    # Suppressed is not zero.
    algeria = call("nationality", "--nationality", "algeria", pages=pages())["results"]
    assert algeria[0]["value"] is None and "fewer than five" in algeria[0]["note"]
    assert call("nationality", "--kind", "approved", "--nationality", "total", pages=pages())["results"][0]["value"] == 392
    # Listed among claims only: never five approvals in a year, which is not an unknown name.
    rows = call("nationality", "--kind", "approved", "--nationality", "Algeria", "--from", "2025", pages=pages())["results"]
    assert [(r["year_ended_june"], r["value"]) for r in rows] == [(2025, None), (2026, None)] and "fewer than five" in rows[0]["note"]


def bad_input():
    for arguments in (("claims", "--year", "2015"), ("claims", "--year", "2027"), ("claims", "--year", "last"),
                      ("claims", "--year", ""), ("claims", "--from", "2026", "--to", "2020"), ("claims", "--year", "2020", "--from", "2019"),
                      ("nationality", "--nationality", "Narnia"), ("nationality", "--kind", "declined"), ("unknown",)):
        assert call(*arguments, pages=pages(), expect=2)["error"]["type"] == "invalid_input"


def odd_cell_is_left_out():
    row = row_of("Declined*", OVERVIEW)
    result = call("claims", pages=pages(edit(row, {"L": "see note"})))
    assert len(result["results"]) == 4 and result["meta"]["partial"] and result["meta"]["skipped"]["count"] == 1
    gap = call("claims", pages=pages(edit(row, {"L": ".."})))["results"]
    assert next(r for r in gap if r["measure"].startswith("Declined"))["value"] is None
    rate = call("claims", pages=pages(edit(row_of("Approval Rate", OVERVIEW), {"L": 23.7})))
    assert len(rate["results"]) == 4 and rate["meta"]["partial"]


def changed_source():
    assert call("claims", pages=pages(edit(row_of("Claims", OVERVIEW), {"A": "Lodged"})), expect=6)
    assert call("claims", pages=pages(edit(row_of("Overview", OVERVIEW), {"B": "Jan"})), expect=6)
    assert call("claims", pages=pages(edit(4, {"A": "Current to 31 December 2026"})), expect=6)
    assert call("nationality", pages=pages(edit(row_of("Total", CLAIMS), {"A": "All"})), expect=6)
    assert call("claims", pages=lambda url: SEARCH if "/search/" in url else b"<html>maintenance</html>", expect=6)


def outages_and_editions():
    assert call("claims", pages=broken(4), expect=4)["error"]["type"] == "blocked"
    assert call("claims", pages=broken(5), expect=5)["error"]["type"] == "upstream_unavailable"
    # The search is down or lists nothing that fits: answer from the known edition, and say so.
    for search in (b"<html></html>", SEARCH.replace(b"claims and decisions", b"claims and outcomes")):
        result = call("claims", pages=pages(search=search))
        assert result["results"] and result["meta"]["edition_confirmed"] is False and "Could not confirm" in result["meta"]["warnings"][0]
    # A newer edition at a new address is the one that gets read.
    asked = []
    newer = SEARCH.replace("2016–2026".encode(), "2017–2027".encode()).replace(b"tFcbPdhfrCfVpfdN", b"NewEditionTable1")

    def watch(url):
        asked.append(url)
        return newer if "/search/" in url else offline.workbook(PACK)
    assert call("claims", pages=watch)["meta"]["edition_confirmed"]
    assert asked[1] == "https://figure.nz/table/NewEditionTable1/download-source-dataset"


CHECKS = (overview, nationalities, bad_input, odd_cell_is_left_out, changed_source, outages_and_editions)


def _live_claims(payload):
    values = {r["measure"]: r["value"] for r in payload["results"] if r["year_ended_june"] == 2026}
    assert values["Claims"] == 2123 and values["Approval rate"] == 23.7, values


def _live_nationality(payload):
    total = [r["value"] for r in payload["results"] if r["nationality"] == "Total"]
    assert total and sum(r["value"] for r in payload["results"]) == 2 * total[0]


LIVE = ((("claims", "--from", "2026"), _live_claims), (("nationality", "--kind", "approved"), _live_nationality))
