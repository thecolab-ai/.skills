#!/usr/bin/env python3
"""Offline host rate and CLI checks."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
BOARD, STAY = [(ROOT / f"tests/fixtures/{k}.html").read_text(encoding="utf-8") for k in cli.URLS]


def run(kind, page, code=0, today=date(2026, 12, 23), suffix="", canonical=None):
    canonical = canonical or kind
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", cli.URLS.get(canonical, "") + suffix)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as fetch:
        data = cli.lookup([kind, "--json"], today)
    assert data.get("error", {}).get("code", 0) == code, data
    if code == 2:
        fetch.assert_not_called()
    else:
        assert data["meta"]["source_url"] == cli.URLS[canonical] == fetch.call_args.args[0]
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not data["results"]
    return data


def check_fixtures():
    run("boarders", BOARD, suffix="/")
    run("boarders", BOARD, suffix="/other", code=6)
    run("boarders", BOARD.replace("</html>", "<a rel = 'next'>Next</a></html>"), code=6)
    board = run("boarders", BOARD)
    assert board["meta"]["latest_data"] == "2026-09-15"
    assert "4 or fewer" in board["meta"]["conditions"][1]
    assert board["results"] == [dict(income_year="2025-2026", category="boarder or home-stay student",
                                     amount="245", unit="NZD per person per week")]
    stay = run("short-stay", STAY)
    assert stay["meta"]["latest_data"] == "2026-06-29"
    assert "100 nights" in stay["meta"]["conditions"][4]
    assert [(r["category"], r["amount"]) for r in stay["results"]] == [
        ("homeowner", "65"), ("non-homeowner", "59")]
    assert all(r["unit"] == "NZD per room per night" and r["income_year"] == "2025-26"
               for r in stay["results"])
    examples = board["meta"]["cost_examples"]
    assert examples["Weekly standard costs"] == ["food", "power", "phone and internet."]
    assert "mortgage interest or rent" in examples["Annual housing standard costs"]
    assert "fuel" in examples["Annual transport standard costs"]
    assert "May" in board["meta"]["rate_timing"]
    assert "cannot claim expenses" in stay["meta"]["application"][-1]
    assert "exempt income" in stay["meta"]["application"][0]
    assert "nights" in stay["meta"]["records"][0] and "how much" in stay["meta"]["records"][1]
    for kind in ("home–stay", "Homestay", "‘bōarders’", "home stay students", "home-stay student", "boarder"):
        assert run(kind, BOARD, canonical="boarders")["results"] == board["results"]
    varied = STAY.replace("short-stay", "shōrt–stay").replace("you're", "you&rsquo;re").replace("2025-26", "2025—26")
    for kind in ("“Shōrt–stay”", "short stay", "shortstay", "short stays"):
        assert run(kind, varied, canonical="short-stay")["results"] == stay["results"]
    assert run("boarders", BOARD.replace("May", "June"))["meta"]["rate_timing"].startswith("We usually set the rate in June")
    assert run("short-stay", STAY.replace("$59", "$59.50"))["results"][1]["amount"] == "59.50"
    full = run("short-stay", STAY.replace("2025-26", "2025-2026"))
    assert full["results"][0]["income_year"] == "2025-2026"
    for old, new, index in [("$65", "?", 0), ("$59", "$0", 1), ("$59", "", 1), ("$65", "$6’5", 0)]:
        partial = run("short-stay", STAY.replace(old, new))
        assert partial["results"] == [stay["results"][1 - index]]
        assert partial["meta"]["total"] == 2 and partial["meta"]["skipped"] == 1
        assert partial["meta"]["skipped_rows"] == [stay["results"][index]["category"]]
    for kind, page, words in [
        ("boarders", BOARD, ["Annual transport", "May", "food"]),
        ("short-stay", STAY.replace("$59", "?"), ["Skipped 1", "non-homeowner", "how many nights", "exempt income"]),
    ]:
        out = io.StringIO()
        with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "", cli.URLS[kind])):
            assert cli.main([kind]) == 0
        assert all(word in out.getvalue() for word in words)
    run("flatmates", "", 2)
    for rel in ("nofollow NeXt", "prev", "alternate prev"):
        run("short-stay", STAY.replace("</html>", f'<a rel="{rel}" href="?page=2">More</a></html>'), code=6)
    run("boarders", BOARD.replace("2025-2026", "20’25-2026"), code=6)
    run("short-stay", STAY.replace("2025-26", "2025-2’6"), code=6)
    for price in ("$65", "$59"):
        run("short-stay", STAY.replace(price, price + " per week"), code=6)
    assert "480" in run("boarders", BOARD, today=date(2028, 1, 1))["meta"]["warning"]
    for page in ("", BOARD[:-10], BOARD.replace("$245", "$"), BOARD.replace("2025-", "2024-"),
                 BOARD.replace("usually set", "update"), BOARD.replace("Annual transport", "Other"),
                 BOARD.replace("Weekly standard", "Daily standard"), BOARD + '<a rel="next">'):
        run("boarders", page, 6)
    for page in (STAY.replace("each room", "each guest"), STAY.replace("$59", "$0").replace("$65", "?"),
                 STAY.replace("<li>how much rental income you earned.</li>", ""),
                 STAY.replace("per night", "per day"), STAY.replace("<li>", "", 1),
                 STAY.replace("2025-26", "2025-27"), STAY.replace("29 Jun 2026", "29 Jun 2028")):
        run("short-stay", page, 6)
    run("short-stay", cli.nzfetch.FetchError("timeout"), 5)
    run("boarders", cli.nzfetch.Blocked("challenge"), 4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run("short-stay", limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
