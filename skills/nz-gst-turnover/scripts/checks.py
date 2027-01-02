"""Fixture checks (offline) and live probes for nz-gst-turnover."""
import copy

import offline
from offline import as_text, broken, call, load

COMMAND = "gst"
PAGE = (offline.FIXTURES / "page.html").read_bytes()
BOOK = load("gst.json")
SHEET = "Table - GST statistics"
FILERS, GST = 0, 1


def pages(book=BOOK, page=PAGE):
    return lambda url: offline.workbook(book) if ".xlsx" in url else page


def edit(block, label, cells):
    book = copy.deepcopy(BOOK)
    [row for row in book[SHEET].values() if str(row.get("A", "")).startswith(label)][block].update(cells)
    return book


def filers():
    result = call("filers", pages=pages())
    rows = result["results"]
    assert len(rows) == 12 and rows[-1]["turnover_band"] == "Total" and rows[-1]["value"] == 681343 and rows[-1]["unit"] == "filers"
    assert rows[0] == {"year_ended_march": 2026, "turnover_band": "No turnover", "from_dollars": 0, "to_dollars": 0, "measure": "GST filers",
                       "value": 97554, "unit": "filers"}
    assert result["meta"]["latest_data"] == "year ended 31 March 2026" and result["meta"]["released"] == "2026-08-24" and not result["meta"]["warnings"]


def gst():
    rows = {r["turnover_band"]: r for r in call("gst", pages=pages())["results"]}
    assert rows["Total"]["value"] == 29807.6 and rows["Total"]["unit"] == "NZD million" and rows["No turnover"]["value"] == -976.6
    assert "No turnover: -$976.6 million" in as_text("gst", pages=pages())
    notes = call("gst", "--from", "2024", pages=pages())["meta"]["notes"]
    assert any("Customs" in n for n in notes) and "Revised in this release: 2024, 2025." in notes and "New in this release: 2026." in notes


def one_band():
    for asked, value in (("1 to 60000", 160160), ("$60,001 to $250,000", 195362), ("60001-250000", 195362), ("over 100000000", 1317),
                         ("Greater than $100,000,000", 1317), ("zero", 97554), ("total", 681343)):
        assert [r["value"] for r in call("filers", "--band", asked, pages=pages())["results"]] == [value], asked
    assert len(call("filers", "--band", "total", "--from", "2001", pages=pages())["results"]) == 26


def bad_input():
    for arguments in (("filers", "--band", "60000"), ("filers", "--band", "over 60000"), ("filers", "--band", "0 to 60000"), ("filers", "--band", "small"),
                      ("filers", "--band", ""), ("filers", "--band", "not 1 to 60000"), ("gst", "--year", "2000"), ("gst", "--year", "2027"),
                      ("gst", "--from", "2024", "--to", "2020"), ("industry",)):
        assert call(*arguments, pages=pages(), expect=2)["error"]["type"] == "invalid_input", arguments


def odd_cell_is_left_out():
    odd = call("filers", pages=pages(edit(FILERS, "$1 to", {"AA": "tbc"})))
    assert len(odd["results"]) == 11 and odd["meta"]["partial"] and odd["meta"]["skipped"]["count"] == 1
    gap = call("filers", "--band", "1 to 60000", pages=pages(edit(FILERS, "$1 to", {"AA": "n.a."})))["results"]
    assert gap[0]["value"] is None and gap[0]["note"]


def changed_source():
    assert call("filers", pages=pages(edit(FILERS, "$1 to", {"AA": 16016.0})), expect=6)
    assert call("gst", pages=pages(edit(GST, "$1 to", {"A": "Small"})), expect=6)
    assert call("gst", pages=pages(edit(GST, "Turnover Band", {"AA": 46234.0})), expect=6)
    assert call("gst", pages=pages(edit(0, "Net Inland Revenue GST by", {"A": "Other"})), expect=6)


def outages_and_moved_files():
    assert call(COMMAND, pages=broken(4), expect=4)["error"]["type"] == "blocked"
    assert call(COMMAND, pages=broken(5), expect=5)["error"]["type"] == "upstream_unavailable"
    assert call(COMMAND, pages=lambda url: b"<html>maintenance</html>" if ".xlsx" in url else PAGE, expect=6)
    result = call(COMMAND, pages=pages(page=b"<html></html>"))
    assert result["results"] and result["meta"]["file_confirmed"] is False and "Could not confirm" in result["meta"]["warnings"][0]


def year_and_provenance():
    import re
    command = "gst"
    assert call(command, "--year", "2024/1925", pages=pages(), expect=2)
    assert call(command, "--year", "2024/25", pages=pages())["results"]
    for stamp, day in ((b"20260926113000", "2026-09-26"), (b"20260927113000", "2026-09-28"), (b"20261301120000", None)):
        page = re.sub(rb"modified=\d+", b"modified=" + stamp, PAGE)
        assert call(command, pages=pages(page=page))["meta"].get("released") == day
    assert "https://www.ird.govt.nz/about-us/tax-statistics/licensing" in (offline.FIXTURES.parents[1] / "SKILL.md").read_text()


def damaged_tables():
    assert call("filers", pages=pages(edit(FILERS, "Turnover Band", {"A": "missing"})), expect=6)
    assert call("gst", pages=pages(edit(GST, "Turnover Band", {"AA": "tbc"})), expect=6)
    book = copy.deepcopy(BOOK)
    del book[SHEET]["24"]["AA"]
    assert call("gst", pages=pages(book), expect=6)
    title = "Net Inland Revenue GST by Turnover Band ($000)"
    assert call("gst", pages=pages(edit(0, "Net Inland Revenue GST by", {"A": title})), expect=6)
    assert call("filers", "--band", "1 to 60000", pages=pages(edit(FILERS, "$1 to", {"AA": "tbc"})), expect=6)
    assert call("filers", "--band", "zero", pages=pages(edit(FILERS, "0", {"A": "$1 to $10", "AA": "n.a."})), expect=6)


CHECKS = (year_and_provenance, damaged_tables, filers, gst, one_band, bad_input, odd_cell_is_left_out, changed_source, outages_and_moved_files)


def _live_filers(payload):
    values = [r["value"] for r in payload["results"]]
    assert len(values) == 12 and sum(values[:-1]) == values[-1] and 550000 < values[-1] < 900000, values


def _live_gst(payload):
    assert 25000 < payload["results"][0]["value"] < 45000, payload["results"]


LIVE = ((("filers",), _live_filers), (("gst", "--band", "total", "--year", "2026"), _live_gst))
