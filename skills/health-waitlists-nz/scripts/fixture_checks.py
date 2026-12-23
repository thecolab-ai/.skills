#!/usr/bin/env python3
"""Offline checks on trimmed Health NZ rows. Real counts of 1 to 4 were replaced with 3."""
from __future__ import annotations

import contextlib
import copy
import io
import json
from datetime import date
from pathlib import Path
from typing import Any

import cli
import waitlists
from fixture_workbook import build
from support import SkillError

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
Q1 = json.loads((FIXTURES / "extract-q1.json").read_text(encoding="utf-8"))
Q4 = json.loads((FIXTURES / "extract-q4.json").read_text(encoding="utf-8"))
Q1_URL = waitlists.file_url((2026, 1))
Q4_URL = waitlists.file_url((2025, 4))
TODAY = date(2026, 12, 22)


def ask(argv: list[str], files: dict[str, Any] | None = None, today: date = TODAY) -> tuple[int, dict[str, Any]]:
    """Run the real CLI with the network replaced by fixture files or errors."""
    files = {Q1_URL: Q1} if files is None else files

    def fake_fetch(url: str, host: str, *, max_bytes: int | None = None) -> bytes:
        found = files.get(url, SkillError(4, "network error: blocked: HTTP 403"))
        if isinstance(found, SkillError):
            raise found
        return found if isinstance(found, bytes) else build(found)

    saved = waitlists.fetch, cli.current_date
    waitlists.fetch, cli.current_date = fake_fetch, lambda: today
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            code = cli.main([*argv, "--json"])
    finally:
        waitlists.fetch, cli.current_date = saved
    return code, json.loads(out.getvalue())


def fails(code: int, text: str, argv: list[str], files: dict[str, Any] | None = None, today: date = TODAY) -> None:
    got, payload = ask(argv, files, today)
    assert got == code and payload["results"] == [], (got, payload)
    assert text in payload["error"]["message"], payload["error"]


def edited(sheet: str, change: Any) -> dict[str, Any]:
    book = copy.deepcopy(Q1)
    change(book[sheet])
    return {Q1_URL: book}


def totals_and_labels() -> None:
    code, payload = ask(["waits", "--type", "fsa", "--specialty", "cardiology"])
    row = payload["results"][0]
    assert code == 0 and row["total_waiting"] == 1282 + 56 and row["waiting_under_120_days"] == 1127 + 53
    assert row["percent_under_120_days"] == 88.2 and row["as_at"] == "2026-09-30" and row["threshold"] == "120 days"
    assert "First specialist" in row["waitlist"] and "people" in row["unit"] and "specialist" in payload["meta"]["population"]
    code, payload = ask(["summary"])
    assert ["FSA" in r["waitlist"] for r in payload["results"]] == [True, False]
    code, payload = ask(["waits", "--type", "fsa", "--by", "district", "--specialty", "cardiology"])
    assert [r["district"] for r in payload["results"]] == ["Canterbury", "West Coast"]
    assert payload["meta"]["no_row_in_source_for"] == ["Wairarapa"]
    # Regression: districts outside the region asked for were listed as missing from the source.
    argv = ["waits", "--type", "fsa", "--by", "district", "--region", "waipounamu"]
    code, payload = ask(argv)
    assert len(payload["results"]) == 2 and "no_row_in_source_for" not in payload["meta"], payload["meta"]
    files = edited("FSA Waitlist", lambda rows: rows.__setitem__(slice(None), [r for r in rows if not (r[3] == "West Coast" and r[4] == "Cardiology")]))
    _, payload = ask([*argv, "--specialty", "cardiology"], files)
    assert payload["meta"]["no_row_in_source_for"] == ["West Coast"], payload["meta"]
    # Regression: a regional or national total left out districts with no row for the specialty and said nothing.
    regional = ["--type", "fsa", "--region", "waipounamu", "--specialty", "cardiology"]
    _, payload = ask(["waits", *regional], files)
    row = payload["results"][0]
    assert row["total_waiting"] == 1282 and row["districts_without_row"] == ["West Coast"], row
    assert "leaves out 1 district(s)" in row["status"] and "Do not read it as a zero" in payload["meta"]["districts_without_row"]
    _, payload = ask(["trend", *regional, "--months", "1"], files)
    assert payload["results"][-1]["districts_without_row"] == ["West Coast"], payload["results"]
    for by in ("specialty", "region"):
        _, payload = ask(["waits", "--type", "fsa", "--region", "waipounamu", "--by", "specialty"] if by == "specialty" else ["waits", "--type", "fsa", "--specialty", "cardiology", "--by", "region"], files)
        row = next(r for r in payload["results"] if r["specialty"] == "Cardiology" and r["region"] == "Te Waipounamu")
        assert row["districts_without_row"] == ["West Coast"], (by, row)
    _, payload = ask(["waits", "--type", "fsa", "--specialty", "cardiology"], files)
    assert payload["results"][0]["districts_without_row"] == ["Wairarapa", "West Coast"], payload["results"]
    # With no row at all, the districts are still named.
    _, payload = ask(["waits", "--type", "fsa", "--region", "te ikaroa", "--specialty", "cardiology"])
    assert payload["results"][0]["total_waiting"] is None and payload["results"][0]["districts_without_row"] == ["Wairarapa"], payload["results"]
    # A total nothing is missing from, or for one district, says nothing about it.
    for extra in ([], ["--region", "waipounamu"], ["--district", "west coast"]):
        _, payload = ask(["waits", "--type", "fsa", *extra])
        assert payload["results"][0]["status"] == "published" and "districts_without_row" not in {**payload["results"][0], **payload["meta"]}, payload
    code, payload = ask(["trend", "--type", "elective", "--district", "canterbury", "--months", "3"])
    assert [r["as_at"] for r in payload["results"]] == ["2026-07-31", "2026-08-31", "2026-09-30"]
    # Months that leave out different districts are not like for like.
    drop = edited("Elective Waitlist", lambda rows: rows.__setitem__(slice(None), [r for r in rows if not (r[1] == 46295 and r[3] == "Canterbury")]))
    _, payload = ask(["trend", "--type", "elective", "--months", "3"], drop)
    assert any("do not all cover the same districts" in w for w in payload["meta"]["warnings"]), payload["meta"]
    assert payload["results"][-1]["districts_without_row"] == ["Canterbury"]
    # Regression: --months counted back from the newest month, so an earlier --to lost months or failed.
    trend = lambda *extra: ask(["trend", "--type", "elective", *extra])  # noqa: E731
    code, payload = trend("--to", "2026-08", "--months", "2")
    assert [r["as_at"] for r in payload["results"]] == ["2026-07-31", "2026-08-31"], payload
    code, payload = trend("--to", "2026-07", "--months", "1")
    assert code == 0 and [r["as_at"] for r in payload["results"]] == ["2026-07-31"], payload
    # A longer count stops at the first month the file has.
    code, payload = trend("--to", "2026-07")
    assert code == 0 and payload["results"][-1]["as_at"] == "2026-07-31", payload
    # and says how many of the months asked for it could not give.
    assert f"PARTIAL: {13 - len(payload['results'])} of the 13" in payload["meta"]["warnings"][-1], payload
    assert trend("--to", "2026-07", "--months", "99999")[1]["results"] == payload["results"]


def small_and_hidden_counts() -> None:
    _, payload = ask(["waits", "--type", "elective", "--district", "wairarapa", "--by", "ethnicity"])
    pacific = next(r for r in payload["results"] if r["ethnicity"] == "Pacific")
    # This file publishes 3 of 6: small published counts are shown, with everything worked out from them.
    shown = [pacific[key] for key in ("waiting_under_120_days", "total_waiting", "waiting_120_days_or_more", "percent_under_120_days", "status")]
    assert shown == [3, 6, 3, 50.0, "published"], pacific
    # The older file hides them itself: a total over hidden cells is a range, never a number.
    _, payload = ask(["waits", "--type", "elective", "--district", "wairarapa"], {Q4_URL: Q4})
    row = payload["results"][0]
    assert row["total_waiting"] is None and row["total_waiting_range"] == [111, 114] and row["status"].startswith("partly unknown")
    assert "waitlist-detail-extract-q1-2026-27.xlsx" in payload["meta"]["warnings"][0]
    _, payload = ask(["waits", "--type", "elective", "--district", "wairarapa", "--ethnicity", "pacific"], {Q4_URL: Q4})
    assert payload["results"][0]["total_waiting"] == "<5"


def hidden_counts_can_change_the_ranking() -> None:
    # Regression: Capital and Coast (132) was given as the longest queue when Waikato's hidden total was 130 to 133. It was 133.
    def rows(**districts: list[object]) -> dict[str, Any]:
        book = copy.deepcopy(Q4)
        book["Elective Waitlist"][1:] = [
            ["Elective Waitlist", 46203, "North", name, "Neurosurgery", f"Group {number}", 0, total]
            for name, totals in districts.items() for number, total in enumerate(totals)
        ]
        return {Q4_URL: book}

    def doubt(files: dict[str, Any], *extra: str) -> tuple[list[str], str]:
        code, payload = ask(["waits", "--type", "elective", "--by", "district", *extra], files)
        assert code == 0, payload
        found = [w for w in payload["meta"].get("warnings", []) if w.startswith("RANKING UNCERTAIN")]
        assert len(found) <= 1, found
        return [r["district"] for r in payload["results"]], found[0] if found else ""

    close = rows(Capital=[132], Waikato=[129, "<5"], Taranaki=[100, "<5"])
    order, warning = doubt(close, "--limit", "1")
    assert order == ["Capital"] and "Waikato (130 to 133, not shown)" in warning and "Taranaki" not in warning, warning
    order, warning = doubt(close)
    assert order == ["Capital", "Waikato", "Taranaki"] and "Waikato (130 to 133)." in warning, warning
    # A tie at best is not a longer queue, and published totals are never in doubt.
    assert doubt(rows(Capital=[133], Waikato=[129, "<5"]), "--limit", "1") == (["Capital"], "")
    assert doubt(rows(Capital=[133], Waikato=[133], Taranaki=[2]))[1] == ""
    # The row on top can be the hidden one, and a lone <5 can be 1 to 4.
    assert "Waikato (129 to 132, not shown)" in doubt(rows(Capital=[129, "<5"], Waikato=[128, "<5"]), "--limit", "1")[1]
    assert "Waikato (1 to 4)" in doubt(rows(Capital=[3], Waikato=["<5"]))[1]
    # Below the cut, order among rows nobody sees doesn't matter.
    assert doubt(rows(Capital=[500], Waikato=[100], Taranaki=[97, "<5", "<5"]), "--limit", "1")[1] == ""


def each_count_is_hidden_on_its_own() -> None:
    """A published count, a zero above all, never takes the <5 marker of the count beside it."""
    argv = ["waits", "--type", "fsa", "--district", "wairarapa", "--specialty", "ear nose throat"]

    def one(under: object, total: object) -> dict[str, Any]:
        book = copy.deepcopy(Q4)
        book["FSA Waitlist"][1][5:] = [under, total]
        code, payload = ask(argv, {Q4_URL: book})
        assert code == 0, payload
        return payload["results"][0]

    # Same shape as MidCentral endocrinology, March 2016, in the real file: 0 published, total hidden.
    for under, total, want in (
        (0, "<5", (0, "<5", None)),
        ("<5", "<5", ("<5", "<5", None)),
        ("<5", 13, ("<5", 13, None)),
        (0, 61, (0, 61, 61)),
        (0, 0, (0, 0, 0)),
        (7, 7, (7, 7, 0)),
        (4, 4, (4, 4, 0)),  # Capital and Coast cardiothoracic, January 2015, in the real Q1 2026-27 file
        (1, 4, (1, 4, 3)),
        (0, 1, (0, 1, 1)),
        (60, 62, (60, 62, 2)),
        (3, "<5", (3, "<5", None)),
        ("<5", 6, ("<5", 6, None)),
        (-2, 3, (None, 3, None)),
        (-2, "<5", (None, "<5", None)),
        (-2, 0, (None, 0, None)),
    ):
        row = one(under, total)
        got = (row["waiting_under_120_days"], row["total_waiting"], row["waiting_120_days_or_more"])
        assert got == want, (under, total, row)
        assert row["percent_under_120_days"] == {(0, 61): 0.0, (7, 7): 100.0, (4, 4): 100.0, (1, 4): 25.0, (0, 1): 0.0, (60, 62): 96.8}.get((under, total)), row
        assert (row["status"] == "published") == (isinstance(total, int) and isinstance(under, int) and under >= 0), row
    assert one(0, "<5")["status"] == "the source shows the total count as <5"
    # Summed rows keep the same rule: the known side stays a number.
    book = copy.deepcopy(Q4)
    book["FSA Waitlist"][1][5:] = [0, "<5"]
    _, payload = ask(["waits", "--type", "fsa", "--specialty", "ear nose throat"], {Q4_URL: book})
    row = payload["results"][0]
    assert row["waiting_under_120_days"] == 1129 + 67 and row["total_waiting"] is None and row["total_waiting_range"] == [1982, 1985], row
    # Small published counts in several rows add up to a plain number.
    book = copy.deepcopy(Q4)
    for line in book["FSA Waitlist"][1:]:
        line[5:] = [1, 1]
    _, payload = ask(["waits", "--type", "fsa", "--specialty", "ear nose throat"], {Q4_URL: book})
    row = payload["results"][0]
    assert 1 <= row["total_waiting"] <= 4 and row["total_waiting"] == row["waiting_under_120_days"] and row["status"] == "published", row
    # Markers that contradict the published count beside them are a broken file.
    for under, total in ((90, "<5"), (5, "<5"), ("<5", 0)):
        book["FSA Waitlist"][1][5:] = [under, total]
        fails(6, "contradict", argv, {Q4_URL: book})


def impossible_and_absent_rows() -> None:
    _, payload = ask(["waits", "--type", "fsa", "--district", "west coast", "--month", "2024-02"])
    row = payload["results"][0]
    assert row["total_waiting"] == 12 and row["waiting_under_120_days"] is None and "impossible negative" in row["status"]
    _, payload = ask(["waits", "--type", "fsa", "--district", "wairarapa", "--specialty", "cardiology"])
    row = payload["results"][0]
    assert row["total_waiting"] is None and "not a zero" in row["status"]
    files = edited("FSA Waitlist", lambda rows: rows.__setitem__(slice(None), [r for r in rows if not (r[1] == 46295 and r[3] == "Canterbury")]))
    _, payload = ask(["waits", "--type", "fsa"], files)
    assert any("PARTIAL" in w and "Canterbury" in w for w in payload["meta"]["warnings"])


def changed_files_fail() -> None:
    argv = ["waits", "--type", "fsa"]
    fails(6, "columns are", argv, edited("FSA Waitlist", lambda rows: rows[0].__setitem__(5, "Waiting under 4 months")))
    fails(6, "missing or extra cell", argv, edited("FSA Waitlist", lambda rows: rows[3].__setitem__(6, None)))
    fails(6, "unexpected count", argv, edited("FSA Waitlist", lambda rows: rows[3].__setitem__(6, "n/a")))
    fails(6, "exceeds the total", argv, edited("FSA Waitlist", lambda rows: rows[3].__setitem__(5, 99999)))
    fails(6, "repeats a row", argv, edited("FSA Waitlist", lambda rows: rows.append(rows[3])))
    fails(6, "has no rows", argv, edited("FSA Waitlist", lambda rows: rows.__delitem__(slice(1, None))))
    fails(6, "missing worksheet", argv, {Q1_URL: {k: v for k, v in Q1.items() if k != "Elective Waitlist"}})
    fails(6, "not an .xlsx", argv, {Q1_URL: b"<html>Sorry</html>"})
    fails(6, "not what its name says", argv, {Q1_URL: Q4})


def stale_and_blocked() -> None:
    _, payload = ask(["waits", "--type", "fsa"])
    assert "warnings" not in payload["meta"] and payload["meta"]["latest_data"] == "2026-09-30"
    _, payload = ask(["waits", "--type", "fsa"], today=date(2027, 7, 1))
    assert any(w.startswith("STALE") for w in payload["meta"]["warnings"])
    fails(4, "refused every expected name", ["summary"], {})
    fails(5, "timed out", ["summary"], {Q1_URL: SkillError(5, "network error: timed out"), Q4_URL: Q4})


def filter_choices() -> None:
    fails(2, "must look like", ["trend", "--type", "fsa", "--from", ""])
    for command in ("waits", "trend"):
        fails(2, "Te Waipounamu", [command, "--type", "fsa", "--district", "Canterbury", "--region", "Central"])
    fails(2, "cannot be used together", ["waits", "--type", "fsa", "--district", "Wairarapa", "--specialty", "cardiology", "--by", "district"])
    code, payload = ask(["latest"])
    fsa, elective = payload["results"]
    assert code == 0 and fsa["districts_by_region"]["Te Waipounamu"] == ["Canterbury", "West Coast"]
    assert "ethnicities" not in fsa and "Māori" in elective["ethnicities"]
    code, payload = ask(["waits", "--type", "elective", "--district", "Canterbury", "--region", "waipounamu", "--ethnicity", "maori"])
    assert code == 0 and payload["results"][0]["ethnicity"] == "Māori"
    fails(4, "rate limited", ["latest"], {Q1_URL: SkillError(4, "rate limited", "60"), Q4_URL: Q4})


def bad_input() -> None:
    fails(2, "unknown district", ["waits", "--type", "fsa", "--district", "atlantis"])
    fails(2, "matches more than one", ["waits", "--type", "fsa", "--district", "w"])
    fails(2, "ethnicity", ["waits", "--type", "fsa", "--ethnicity", "pacific"])
    fails(2, "no data for 2030-01", ["waits", "--type", "fsa", "--month", "2030-01"])
    fails(2, "must look like", ["waits", "--type", "fsa", "--month", "September"])
    _, payload = ask(["waits", "--type", "fsa", "--by", "district", "--limit", "1"])
    assert payload["meta"]["truncated"] and payload["meta"]["rows_matched"] == 3 and "PARTIAL" in payload["meta"]["warnings"][0]


def quarter_names() -> None:
    assert waitlists.quarter_of(date(2026, 12, 31)) == (2026, 1) and waitlists.quarter_of(date(2027, 1, 1)) == (2026, 2)
    assert waitlists.quarter_of(date(2026, 4, 1)) == (2025, 3) and waitlists.quarter_of(date(2026, 7, 1)) == (2025, 4)
    assert waitlists.previous_quarter((2026, 1)) == (2025, 4) and Q4_URL.endswith("q4-2025-26.xlsx")


CHECKS = (totals_and_labels, small_and_hidden_counts, hidden_counts_can_change_the_ranking, each_count_is_hidden_on_its_own, impossible_and_absent_rows, changed_files_fail, stale_and_blocked, bad_input, filter_choices, quarter_names)
