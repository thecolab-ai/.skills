#!/usr/bin/env python3
"""Exercise the notice register and product definitions offline."""
import json
from pathlib import Path

import cli
import worksafe as ws
from contract_test import audit_skill
from testkit import check_failures, entries, fixture, run, with_entries, with_paging

LIVE = ["notices", "S2068"]


def check_notices() -> None:
    page, none = fixture("notices.html"), fixture("no-results.html")
    everything = run(["notices"], page)
    meta, rows = everything["meta"], everything["results"]
    assert meta["latest_data"] == "2025-02-25" and meta["matched"] == 8 and not meta["partial"]
    assert [r["notice_date"] for r in rows] == sorted((r["notice_date"] for r in rows), reverse=True)
    duck = rows[0]
    assert duck["gazette_reference"] == "2025-au908" and duck["type"] == "Prohibition notice"
    assert duck["gazette_url"] == cli.GAZETTE_LINK + "2025-au908" and "LKK-65" in duck["abstract"]
    nissan = run(["notices", "nissan", "200V"], page)["results"]
    assert len(nissan) == 1 and nissan[0]["abstract"] is None and nissan[0]["notice_date"] == "2020-11-30"
    # Spaces, dashes and case do not matter, but part of a model number is not a match.
    for typed in (["LKK65"], ["lkk-65"], ["LKK 65"], ["Duck", "ovens"]):
        assert run(["notices", *typed], page)["meta"]["matched"] == 1, typed
    assert run(["notices", "S2068"], page)["meta"]["matched"] == 4
    assert run(["notices", "Serene S 2068"], page)["meta"]["matched"] == 4
    assert not run(["notices", "S 206"], page)["results"]
    part = run(["notices", "S206"], page)
    assert not part["results"] and "does not show the product is approved" in part["meta"]["no_match_note"]
    # No complete match still names the notices that share a word.
    near = run(["notices", "Serene bathroom towel rail"], page)["meta"]
    assert near["matched"] == 0 and len(near["other_notices_with_some_of_the_words"]) >= 4
    for typed in ("prohibition notice", "Prohibition"):
        part = run(["notices", "--type", typed, "--year", "2024", "--limit", "2"], page)["meta"]
        assert part["matched"] == 6 and part["returned"] == 2 and part["truncated"]
    empty = run(["notices", "--type", "Warning sign", "--year", "2025"], page)
    assert empty["results"] == [] and empty["meta"]["register_entries_read"] == 8
    for bad in (["--type", "recall"], ["--year", "1999"], ["--limit", "-1"], ["  "], ["-"]):
        run(["notices", *bad], page, 2)
    assert "Nothing matched." in run(["notices", "zzqxv"], page, json_output=False)
    # The whole register can't be empty.
    run(["notices"], none, 6)


def check_odd_notices() -> None:
    page = fixture("notices.html")
    start = page.rindex('<div class="row">', 0, page.index("Abstract:"))
    optional = run(["notices"], page[:start] + page[page.index('<div class="row empty">', start):])
    assert optional["meta"]["matched"] == 8 and optional["results"][0]["abstract"] is None
    held = entries(page)
    for old, new in (("25 February 2025</time>", "26 February 2025</time>"), ("gazette.govt.nz/notice/id/2025-au908", "example.org"),
                     ("Gazette type:", "Kind:")):
        odd = with_entries(page, [held[0].replace(old, new), *held[1:]])
        meta = run(["notices"], odd)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and "LKK" in meta["skipped"][0] and meta["matched"] == 7
        assert "PARTIAL ANSWER" in run(["notices"], odd, json_output=False)
    run(["notices"], page.replace("Notice date:", "When:"), 6)
    # WorkSafe says there are more than it lists.
    assert run(["notices"], with_paging(page, 10))["meta"]["missing_count"] == 2
    run(["notices"], page.replace("Found <strong>8</strong> results", "Many results"), 6)


def check_paging() -> None:
    page = fixture("notices.html")
    held = entries(page)

    def numbered(start, size):
        made = [held[7].replace("2020-au5440", f"2020-au{n}") for n in range(start, start + size)]
        return with_entries(page, made)

    more = cli.NOTICES + "?start=20"
    pages = {cli.NOTICES: with_paging(numbered(100, 20), 25, more), "?start=20": with_paging(numbered(120, 5), 25)}
    full = run(["notices", "--limit", "0"], pages)
    assert full["meta"]["matched"] == 25 and not full["meta"]["partial"]
    # One entry moved to the next page between requests, hiding another.
    pages["?start=20"] = with_paging(numbered(119, 5), 25)
    moved = run(["notices"], pages)["meta"]
    assert moved["register_entries_read"] == 24 and moved["partial"] and moved["missing_count"] == 1
    # The counter falls by one on the last page although nothing is missing.
    pages["?start=20"] = with_paging(numbered(120, 4), 24)
    fell = run(["notices"], pages)["meta"]
    assert not fell["partial"] and "25, 24" in fell["count_note"]
    pages["?start=20"] = ws.nzfetch.Blocked("challenge")
    run(["notices"], pages, 4)
    pages["?start=20"] = fixture("no-results.html")
    run(["notices"], pages, 6)
    run(["notices"], with_paging(numbered(100, 19), 25, more), 6)
    run(["notices"], with_paging(numbered(100, 20), 25, "/search?start=20"), 6)


def check_declared() -> None:
    pages = {cli.ELECTRICAL: fixture("electrical.html"), cli.GAS: fixture("gas.html")}
    data = run(["declared"], pages)
    assert [r["product"] for r in data["results"]] == [
        "Blanket", "Bread toaster", "Clothes dryer", "Water heater", "Arc welding machine", "Cabinet heaters"]
    dryer = data["results"][2]
    assert "tumble dryers" in dryer["examples"] and dryer["definition"].endswith("but does not include—\n- a heated towel rail.")
    assert data["results"][4]["group"] == "Electric welding machines" and data["meta"]["latest_data"] == "2021-01-05"
    only = run(["declared", "LPG heater", "--energy", "gas"], pages)
    assert only["meta"]["matched"] == 1 and only["meta"]["latest_data"] == "2018-12-17"
    damaged = pages[cli.GAS].replace("</tbody>", "<tr><td>Other heater</td></tr></tbody>")
    partial = run(["declared"], {**pages, cli.GAS: damaged})["meta"]
    assert partial["matched"] == 6 and partial["partial"] and "Other heater" in partial["skipped"][0]
    missing = run(["declared", "toy robot"], pages)
    assert not missing["results"] and "Another name" in missing["meta"]["no_match_note"]
    run(["declared", "--energy", "oil"], pages, 2)
    pages[cli.ELECTRICAL] = pages[cli.ELECTRICAL].replace("Declared article: Blanket</h3><h4>Definition:", "Declared article: Blanket</h3><h4>Meaning:")
    odd = run(["declared", "--energy", "electricity"], pages)["meta"]
    assert odd["partial"] and "Blanket" in odd["skipped"][0] and odd["matched"] == 4
    pages[cli.GAS] = pages[cli.GAS].replace("Product grouping", "Group")
    run(["declared"], pages, 6)


def check_fixtures() -> None:
    check_notices()
    check_odd_notices()
    check_paging()
    check_declared()
    check_failures(["notices"])
    check_failures(["declared", "--energy", "gas"])


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixtures()
    report["checks"].append("source_fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
