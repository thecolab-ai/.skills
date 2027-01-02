#!/usr/bin/env python3
"""Offline checks on a saved page, then a live request."""
from __future__ import annotations

from datetime import date
from unittest.mock import patch

import cli
import runtime
from check_tools import FIXTURES, failures, invoke, live

PAGE = (FIXTURES / "processing-times.html").read_text(encoding="utf-8")


def ask(page: str = PAGE, *, on: date = date(2026, 12, 17)):
    with patch.object(runtime.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)), \
            patch.object(cli, "today", return_value=on):
        return invoke(cli, "times")


def dates(data: dict) -> dict:
    return {row["queue"]: row["up_to_date"] for row in data["results"]}


def check_fixture() -> None:
    code, data = ask()
    meta = data["meta"]
    assert code == 0 and not meta["partial"] and meta["latest_data"] == "2026-12-16"
    assert dates(data) == {"priority-1-review": "2026-12-02", "successful-trials": "2026-12-16", "band-1": None}
    assert data["results"][0]["text"].endswith("priority 1 equipment requests as at 2 December 2026.")
    said = " ".join(meta["page_statements"])
    assert "customisation will have increased reviewing time" in said and "after the processing date" in said
    assert "updated on Mondays and Thursday before 9am" in said and "south of the Bombay Hills" in meta["coverage"]
    assert len(meta["notes"]) == 1
    # Two weeks on with the same dates, the page looks neglected and the answer says so.
    assert any("may be out of date" in note for note in ask(on=date(2026, 12, 30))[1]["meta"]["notes"])

    # The queues are told apart by their words, whatever their order.
    swapped = PAGE.replace("2 December 2026", "9 December 2026").replace("16 December 2026", "3 December 2026")
    assert dates(ask(swapped)[1])["successful-trials"] == "2026-12-03"
    more = PAGE.replace("<p>Band 1", "<p>Repairs are being processed as at 1 December 2026.</p><p>Band 1")
    assert dates(ask(more)[1])["other"] == "2026-12-01"

    # One queue that cannot be read is named, and the other still answers.
    for old, new in (("2 December 2026", "early December"), ("2 December 2026", "2 December 2027"), ("priority 1 equipment requests as", "P1 as"),
                     ("2 December 2026", "31 November 2026"), ("Band 1 equipment", "Other equipment")):
        code, data = ask(PAGE.replace(old, new, 1))
        assert code == 0 and data["meta"]["partial"] and data["meta"]["skipped"], new
        assert dates(data)["successful-trials"] == "2026-12-16"
    for page in (PAGE.replace("as at", "for"), PAGE.replace('id="main-content"', ""), PAGE.replace("</html>", ""),
                 PAGE.replace("processing times", "news")):
        assert ask(page)[0] == 6
    for bad in ([], ["times", "--queue", "1"]):
        assert invoke(cli, *bad)[0] == 2
    failures(cli, "times")


def main() -> int:
    check_fixture()
    print("[PASS] fixture: each queue, stale dates, partial answers and failures")

    def current(data):
        assert dates(data)["priority-1-review"] >= "2026-12-02" and dates(data)["successful-trials"] >= "2026-12-16"

    return 0 if live(cli, "processing dates", ["times"], current) else 1


if __name__ == "__main__":
    raise SystemExit(main())
