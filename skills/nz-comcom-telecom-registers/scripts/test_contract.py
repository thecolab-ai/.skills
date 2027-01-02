#!/usr/bin/env python3
"""Offline checks against real pages of both registers."""
from __future__ import annotations

import copy
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
import cli  # noqa: E402
from contract_test import run_contract_test  # noqa: E402
from frame import Fail, Reply  # noqa: E402

ROWS = json.loads((SKILL / "tests/fixtures/registers.json").read_text(encoding="utf-8"))
HTML = json.loads((SKILL / "tests/fixtures/pages.json").read_text(encoding="utf-8"))
WHEN = "2026-12-30T00:00:00Z"


def ask(*argv: str, rows: dict = ROWS, html: dict = HTML, body: bytes = b"%PDF-1.7") -> tuple[int, dict]:
    last = {}

    def fake(url, hosts, **_):
        key = "chorus" if "horus" in url else "eligible"
        last["key"] = key
        if url in (cli.CHORUS, cli.ELIGIBLE):
            if isinstance(html[key], Fail):
                raise html[key]
            return Reply(html[key].encode(), url, WHEN)
        return Reply(body, url, WHEN)

    def pages(_):
        return [{"page": p["page"], "unreadable": p.get("unreadable"), "rows": [{"x": x, "y": y, "size": size, "text": text, "way": 0, "hidden": None} for x, y, size, text in p["rows"]]}
                for p in rows[last["key"]]]

    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli, "get", side_effect=fake), patch.object(cli, "read_pdf", side_effect=pages), redirect_stdout(out), redirect_stderr(err):
        code = cli.main([*argv, "--json"])
    assert not err.getvalue(), err.getvalue()
    return code, json.loads(out.getvalue())


def chorus() -> None:
    code, data = ask("chorus")
    by = {r["name"]: r for r in data["results"]}
    assert code == 0 and data["meta"]["partial"] is False and len(by) == len(data["results"]) == data["meta"]["entries_in_register"]
    assert not any("update" in name.casefold() for name in by)  # the "Last update" line is not an entry
    assert by["2talk Ltd"]["date"] == "2012-05-08" and by["2talk Ltd"]["restricted"] is False
    # The footnote number sits on a line of its own above the name it belongs to.
    assert by["Airways Corporation of New Zealand Ltd"]["footnotes"][0].startswith("Airways Corporation") and not by["Airnet NZ Ltd"]["footnotes"]
    # A footnote is not always a restriction, and an earlier name in it is searched.
    code, data = ask("chorus", "--name", "Rural Link")
    row, = data["results"]
    assert row["name"] == "Lightwire Ltd" and row["restricted"] is False and row["footnotes"] == ["Previously listed as Rural Link Ltd."]
    assert "Detech International Ltd trading as Technology & Virus Clinic (TVC)" in by  # a name over two lines
    assert all(r["restricted"] for r in ask("chorus", "--restricted")[1]["results"])
    assert data["meta"]["register_dates"]["header_last_updated"] == data["meta"]["register_dates"]["file_name_date"] == "2026-12-15"


def eligible() -> None:
    code, data = ask("access-codes")
    by = {r["name"]: r for r in data["results"]}
    assert code == 0 and len(by) == 22 and data["meta"]["partial"] is False
    assert by["Christchurch City Networks Ltd (trading as Enable Networks)"]["date"] == "2010-10-20"
    now = by["Now New Zealand Ltd"]
    assert (now["status"], now["comment"], now["status_type"]) == ("Updated to Now NZ Ltd from Airnet NZ Ltd", "Change of name May 2014", "renamed")
    assert (by["Snap Internet Ltd"]["status"], by["Snap Internet Ltd"]["comment"]) == ("Removed", "Now Two Degrees New Zealand Ltd")
    assert by["Kordia Ltd"]["status_type"] == "maintained" and by["Jungle Drum Ltd"]["status"] is None and by["Jungle Drum Ltd"]["status_type"] == "blank"
    # The heading is older than the newest entry: both are given.
    assert data["meta"]["register_dates"] == {"header_last_updated": "2025-04", "file_name_date": "2026-10", "newest_entry": "2026-10-28"}
    assert any("2025-04" in note and "2026-10-28" in note for note in data["meta"]["notes"])
    assert [r["name"] for r in ask("access-codes", "--since", "2026-01-01")[1]["results"]] == ["Jungle Drum Ltd"]
    assert {r["status"] for r in ask("access-codes", "--status", "removed")[1]["results"]} == {"Removed"}


def applications() -> None:
    code, data = ask("applications")
    assert code == 0 and data["results"] == [] and "no applications" in data["meta"]["notes"][1] and data["meta"]["partial"] is False
    blank = HTML["chorus"].rindex("<tr>")
    row = "<tr><td>Example Ltd</td><td>1 December 2026</td><td>20 December 2026</td><td>&nbsp;</td></tr><tr><td>&nbsp;</td><td>2 December 2026</td><td></td><td></td></tr>"
    code, data = ask("applications", html={**HTML, "chorus": HTML["chorus"][:blank] + row + HTML["chorus"][blank:]})
    assert data["results"] == [{"name": "Example Ltd", "date_of_application": "1 December 2026", "comments_due": "20 December 2026", "decision_due": None}]
    assert data["meta"]["partial"] and data["meta"]["skipped"] == 1
    assert ask("applications", html={**HTML, "chorus": "<p>moved</p>"})[0] == 6


def faults() -> None:
    code, data = ask("chorus", "--name", "Zzz")
    assert code == 0 and data["results"] == [] and data["meta"]["partial"] is False and any("Not being listed" in n for n in data["meta"]["notes"])
    broken = copy.deepcopy(ROWS)
    row = next(r for r in broken["chorus"][0]["rows"] if r[3].startswith("Astrotel"))
    row[3] = "8 October 2024"
    code, data = ask("chorus", rows=broken)
    assert code == 0 and data["meta"]["partial"] and "has no name" in data["meta"]["skipped_reasons"][0]
    row[3] = "Astrotel Limited | soon"
    code, data = ask("chorus", rows=broken)
    assert code == 0 and data["meta"]["partial"] and "Astrotel" in data["meta"]["skipped_reasons"][0]
    row[3] = "Astrotel Limited | 31 February 2024"
    broken["chorus"][0]["rows"][4][3] = "Last update: 31 November 2026"
    broken["chorus"][0]["rows"][11][3] = "999"
    code, data = ask("chorus", rows=broken)
    assert code == 0 and data["meta"]["partial"] and data["meta"]["register_dates"]["header_last_updated"] is None
    assert not any("Astrotel" in r["name"] for r in data["results"])
    assert next(r for r in data["results"] if r["name"].startswith("Airways"))["restricted"] is None
    broken["chorus"][0]["unreadable"] = "some text is unreadable"
    assert "some text is unreadable" in ask("chorus", rows=broken)[1]["meta"]["skipped_reasons"][0]
    broken["chorus"][1]["rows"] = [[83, 603, 12, "User name | Date added to register"], [83, 585, 12, "No dates"]]
    assert any("no dated entries" in s for s in ask("chorus", rows=broken)[1]["meta"]["skipped_reasons"])
    assert ask("chorus", "--name", "...")[0] == 2
    assert ask("applications", html={**HTML, "chorus": HTML["chorus"].replace("Comments due", "Decision due")})[0] == 6
    assert ask("chorus", rows={**ROWS, "chorus": []})[0] == 6
    assert ask("chorus", body=b"<html>")[0] == 6
    assert ask("chorus", html={**HTML, "chorus": "<p></p>"})[0] == 6
    assert ask("access-codes", html={**HTML, "eligible": Fail(4, "network error: blocked")})[0] == 4
    for argv in (("chorus", "--since", "2026-13-01"), ("access-codes", "--status", "active"), ("chorus", "--limit", "0"), ("chorus", "--name", "")):
        assert ask(*argv)[0] == 2, argv


def fixtures() -> None:
    chorus()
    eligible()
    applications()
    faults()


if __name__ == "__main__":
    fixtures()
    raise SystemExit(run_contract_test(SKILL))
