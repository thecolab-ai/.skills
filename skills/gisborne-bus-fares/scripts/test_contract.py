#!/usr/bin/env python3
"""Check fare rows and CLI errors without contacting the council."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/fares.html").read_text(encoding="utf-8")


def invoke(reply, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]), redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    code, data = invoke(PAGE)
    rows, meta = data["results"], data["meta"]
    assert code == 0 and len(rows) == meta["total"] == 5
    assert meta["latest_data"] == "2025-09-07T14:47:35+12:00"
    assert meta["child_rule"] == "Under 4 example rule" and "Cash transfer exception" in meta["fare_conditions"]
    assert rows[0]["bee_card"] == "$1.25" and rows[0]["bee_card_weekly_cap"] == "$9"
    assert rows[3]["bee_card"] == "Free" and rows[3]["bee_card_daily_cap"] is None
    assert rows[4]["cash"] is None and rows[4]["bee_card"] == "$2"
    assert invoke(PAGE, "--unknown")[0] == 2
    for bad in ("", PAGE[:-10], PAGE.replace("Cash</th>", "Card</th>"), PAGE.replace("$1.25", ""),
                PAGE.replace("2025-", "2099-"), PAGE.replace("dcterms.modified", "unknown"),
                PAGE.replace("<li>Cash transfer exception</li>", ""), PAGE.replace("Free", "TBC"),
                PAGE.replace("<table>", '<a rel="next">Next</a><table>'),
                "".join(l for l in PAGE.splitlines() if not l.startswith("<tr><th>Adult"))):
        assert invoke(bad)[0] == 6
    assert invoke(cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(cli.nzfetch.FetchError("timeout"))[0] == 5


if __name__ == "__main__":
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
