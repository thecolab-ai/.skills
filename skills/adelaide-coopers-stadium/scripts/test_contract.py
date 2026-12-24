#!/usr/bin/env python3
"""Offline venue date, schedule and access checks."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text())
CARDS = [SAMPLE["card"].format(label=label, slug=slug, title=title) for label, slug, title in SAMPLE["events"]]
PAGE = ('<html><main><div class="container pt-2 pb-5 event-items"><div class="row" id="post-loop">'
        + "".join(CARDS) + "</div></div></main></html>")


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=tz)


DETAIL = SAMPLE["detail"]


def lookup(*args, page=PAGE, detail=DETAIL, code=0):
    with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_text", side_effect=[page, detail]):
        result = cli.lookup(args)
    assert result.get("error", {}).get("code", 0) == code, result
    assert result["meta"]["source_url"].startswith(cli.URL) and result["meta"]["retrieved_at"].endswith("Z")
    return result


def checks():
    rows = lookup()["results"]
    assert rows[0]["title"] == "Home & Away" and rows[0]["first_start"] == "2026-12-27T16:20+10:30"
    assert lookup("--find", "CUP")["results"] == rows[1:] and rows[1]["first_start"].endswith("+09:30")
    assert lookup("--date", "2026-12-27")["results"] == rows[:1]
    result = lookup("--schedule", "game")
    match = result["results"][0]
    assert match["running_times"][0] == "4:00pm – Gates 5 & 10 Open" and len(match["running_times"]) == 6
    assert not match["caution"] and result["meta"]["source_url"] == match["url"]
    odd = lookup("--schedule", "game", detail=DETAIL.replace("Match Finish", "Match Start"))
    assert odd["results"][0]["caution"]
    for args in (("--schedule", "unknown"), ("--schedule", "../"), ("--date", "2027-02-29"),
                 ("--find", " "), ("--find", "missing")):
        lookup(*args, code=2)
    for bad in (PAGE.replace("Sunday", "Monday"), PAGE.replace("game/", "game?x"),
                PAGE.replace("Saturday", "Bad"), PAGE.replace(CARDS[1], CARDS[0])):
        partial = lookup(page=bad)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert len(partial["results"]) == 1 and partial["meta"]["listed"] == 2
    for bad in ("", PAGE[:-8], PAGE.replace("<html>", '<html><link rel="next">'), PAGE.replace("post-loop", "other"),
                PAGE.replace("card-subtitle", "changed")):
        lookup(page=bad, code=6)
    for bad in (DETAIL[:-8], DETAIL.replace("2026-10", "2030-10"), DETAIL.replace("game/", "cup/"),
                DETAIL.replace("27 Dec", "28 Dec"), DETAIL.replace("<br>7", "7"), DETAIL.replace("7:30", "1:30"),
                DETAIL.replace("4:20pm –", "4:40pm –"), DETAIL.replace("When", "Where")):
        lookup("--schedule", "game", detail=bad, code=6)
    lookup(page=cli.nzfetch.RateLimited("429"), code=4)
    lookup("--schedule", "game", detail=cli.nzfetch.Blocked("403"), code=4)
    lookup(page=cli.nzfetch.FetchError("timeout"), code=5)


if __name__ == "__main__":
    assert "Stale" in lookup(page=PAGE.replace("2026", "2015").replace("2027", "2016"))["meta"]["notice"]
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(SKILL))
