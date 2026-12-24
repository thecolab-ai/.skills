#!/usr/bin/env python3
"""Offline checks for both WorkSafe indexes."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
COURT = (SKILL / "tests/fixtures/court.html").read_text(encoding="utf-8")
EU = (SKILL / "tests/fixtures/undertakings.html").read_text(encoding="utf-8")
PAGE2 = ["court", "2024", "--page", "2"]
NOTICE = ["undertakings", "2026"]


def read(body=COURT, args=PAGE2):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[body]), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 23)):
        return cli.run([*args, "--json"])


def fixtures():
    out = read()
    info = out["meta"]
    assert info["total"] == 21 and info["partial"] and info["paging_complete"]
    assert info["page"] == 2 and info["next_page"] is None and "start=20" in info["source_url"]
    court, = out["results"]
    assert court["title"] == "Example & Company" and court["listed_date"] == "2024-04-02"
    assert court["fine_text"] == "Starting point $20,000. Final fine $10,000."
    blank = COURT.replace("Starting point $20,000.<br />\nFinal fine $10,000.", " ")
    assert read(blank)["results"][0]["fine_text"] is None
    notice, = read(EU, NOTICE)["results"]
    assert notice["undertaking_status"] == "In progress" and notice["industry"] == "Extractives, Mining"


def hostile():
    start, end = COURT.index("<article"), COURT.index("</article>") + len("</article>")
    cards = "".join(COURT[start:end].replace("example-company", f"example-{i}") for i in range(20))
    first = COURT[:start].replace("&amp;start=20", "") + cards
    controls = ('<button title="Show more results" class="button" data-link="/laws-and-regulations/'
                'prosecutions/court-summaries/?DecisionYear=2024&amp;start=20">Show More</button>')
    meta = read(first + controls + "</html>", PAGE2[:2])["meta"]
    assert meta["next_page"] == 2 and not meta["paging_complete"]
    assert read(first + "</html>", PAGE2[:2])["error"]["code"] == 6
    for bad in ("", COURT[:-10], COURT.replace("start=20", "start=0"), COURT.replace("2024-04", "2025-04"),
                COURT.replace("21</strong>", "22</strong>"), COURT.replace("Fine imposed", "Reparation"),
                COURT.replace("example-company", "../example"), COURT.replace("April", "March")):
        result = read(bad)
        assert not result["results"] and result["error"]["code"] == 6
    assert read(EU.replace("In progress", "Complete"), NOTICE)["error"]["code"] == 6
    assert read(COURT.replace('value="2024"', 'value="2023"'))["error"]["code"] == 2
    for args in (["court", "2099"], ["other", "2024"], ["court", "2024", "--page", "0"]):
        assert read(args=args)["error"]["code"] == 2
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        failure = read(exc)
        assert failure["error"]["code"] == code
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert failure["error"]["retry_after"] == "45"


if __name__ == "__main__":
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
