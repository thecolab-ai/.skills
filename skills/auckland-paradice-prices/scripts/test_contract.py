#!/usr/bin/env python3
"""Check reduced price markup, using synthetic fees."""
from contextlib import redirect_stdout
import io
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/skating.html").read_text(encoding="utf-8")


def query(body=PAGE, venue="avondale", activity="skating"):
    with patch.object(cli, "fetch_text", side_effect=[body]):
        return cli.lookup([venue, activity, "--json"])


def fixtures():
    data = query()
    assert data["meta"]["latest_data"] == "2025-01-02T03:04:05+00:00"
    assert data["meta"]["retrieved_at"].endswith("Z") and "stale" in data["meta"]["warning"]
    assert [r["price"] for r in data["results"]] == ["$12.00", "$8.50", "From $49.00"]
    assert data["results"][1]["basis"] == "With own skates"
    games = ["1 GAME", "$8.00", "Per session", "2 GAMES", "$12.00", "Per session",
             "3 GAMES", "$15.00", "Per session", "Unlimited Fridays", "UNLIMITED", "$20.00",
             "Per session", "UNLIMITED PLAY 7PM-9PM"]
    assert cli.prices(games, "laser")[0][-1]["conditions"] == ["Unlimited Fridays", "UNLIMITED PLAY 7PM-9PM"]
    for damaged in ("Unlimited Fridays", "UNLIMITED PLAY 7PM-9PM"):
        mixed = [s + "\ufffd" if s == damaged else s for s in games]
        rows, _, skipped = cli.prices(mixed, "laser")
        assert [r["option"] for r in rows] == ["1 GAME", "2 GAMES", "3 GAMES"]
        assert len(skipped) == 1 and "UNLIMITED" in skipped[0]
    golf = ["1 ROUND", "$13.00", "9 Hole Round", "GOLF & SKATE", "$29.00", "1 Mini Golf + Skating",
            "FAMILY PASS", "$48.00", "2 Adults, 3 Children", "Group Discounts (8 or more players)",
            "GROUP 8+", "$8.00", "Per Round"]
    assert cli.prices(golf, "golf")[0][-1]["conditions"] == [golf[9]]
    escape = ["1-2 PEOPLE", "$30.00", "Per Person", "3-4 PEOPLE", "$25.00", "Per Person",
              "5-6 PEOPLE", "$20.00", "Per Person", "Group discount price 12 or more $18 each"]
    assert cli.prices(escape, "escape")[0][-1]["price"] == "$18"
    damaged_group = escape[:-1] + [escape[-1].replace("$18", "$1\ufffd")]
    rows, _, skipped = cli.prices(damaged_group, "escape")
    assert len(rows) == 3 and skipped == ["Group discount price"]
    for activity, block, bad, name in (("laser", games, "$20.00", "UNLIMITED"),
                                        ("golf", golf, "$8.00", "GROUP 8+"),
                                        ("escape", escape, "$25.00", "3-4 PEOPLE"),
                                        ("escape", escape, "$18", "Group discount price")):
        rows, _, skipped = cli.prices([s.replace(bad, "$?") for s in block], activity)
        assert skipped == [name] and len(rows) == 3 and not rows[-1]["conditions"]
    for activity, broken, reason in (("golf", [x.replace("8+", "9+") for x in golf], "conflicting thresholds"),
                                     ("laser", games[:-1], "missing hours")):
        rows, _, skipped = cli.prices(broken, activity)
        assert len(rows) == 3 and len(skipped) == 1 and reason in skipped[0]
    try:
        cli.prices(escape[:-1], "escape")
    except ValueError:
        pass
    else:
        raise AssertionError("accepted missing price section")


def partial_rates():
    assert query(venue="“Āvondale”", activity="Ice–Skating")["results"] == query()["results"]
    for name, key in [("mini–golf", "golf"), ("Laser Tag", "laser"), ("escape rooms", "escape"),
                      ("Escape Room", "escape"), ("Breakout", "escape")]:
        assert cli.activity_name(name) == key
    for old, new, label in [("$8.50", "$8.5", "With own skates"),
                            ("<h2>$8.50</h2>", "", "With own skates"),
                            ("With own skates", "Per session", "With own skates"),
                            ("$8.50", "�", "With own skates"),
                            ("From", "", "FAMILY PASS"), ("Per Family", "", "FAMILY PASS")]:
        data = query(PAGE.replace(old, new))
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and label in meta["skipped"][0]
        assert "Skipped 1" in meta["warning"] and meta["total"] == 3 and meta["returned"] == 2
        last = "$8.50" if label == "FAMILY PASS" else "From $49.00"
        assert [r["price"] for r in data["results"]] == ["$12.00", last]
    with patch.object(cli, "fetch_text", return_value=PAGE.replace("From", "")), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["avondale", "skating"]) == 0
        assert "2 of 3" in out.getvalue() and "FAMILY PASS" in out.getvalue() and "$49.00" not in out.getvalue()


def hostile():
    for body in ("", PAGE[:-10], PAGE.replace("AVONDALE", "BOTANY"), PAGE.replace("2025", "2099"),
                 PAGE.replace("$8.50", "$8.50 $7.00"), PAGE.replace("Times:", "Prices:"),
                 PAGE.replace("$", "?"), PAGE.replace("FAMILY PASS", "DIFFERENT PASS"),
                 PAGE.replace("$8.50", "$8.50</h2><h2>$6.00"),
                 PAGE.replace("</html>", '<a rel="next"></a></html>')):
        result = query(body)
        assert not result["results"] and result["error"]["code"] == 6
    assert query(venue="Queenstown")["error"]["code"] == 2
    assert query(activity="golf")["error"]["code"] == 2
    assert query(cli.nzfetch.Blocked("block"))["error"]["code"] == 4
    assert query(cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = query(cli.nzfetch.RateLimited("429", retry_after="45"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "45"


def check_redirects():
    final = cli.BASE + "ice-skating-botany/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", final)):
        assert cli.lookup(["avondale", "skating"])["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    fixtures()
    partial_rates()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
