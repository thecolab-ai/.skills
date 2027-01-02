#!/usr/bin/env python3
"""All five saved articles first (fonts and pictures removed), then one bounded live question."""
from datetime import datetime, timezone
from unittest.mock import patch

from harness import ask, check_envelope, check_failures, cli, live, load

NAMES = ("not-following-rail-signal-indications", "recreational-boating-safety", "safety-workers-rail-corridor", "road-rail-interface",
         "technologies-track-and-locate")
INDEX = load("watchlist.html")
PEERS = "/watchlist/peer-organisations-watchlists"


def page(*names: str) -> bytes:
    return "".join(f'<a href="/sites/default/files/uploads/{n}.pdf">article</a>' for n in names).encode()


SITE = {"org.nz/watchlist": INDEX, **{f"/watchlist/{n}": page(n) for n in NAMES}, **{f"/uploads/{n}.pdf": load(f"{n}.pdf") for n in NAMES}}


def check_fixture():
    asked = []
    code, data = ask("topics", replies=SITE, seen=asked)
    check_envelope(code, data)
    assert [r["url"].rsplit("/", 1)[1] for r in data["results"]] == list(NAMES) and PEERS.encode() in INDEX  # other countries' lists are left out
    assert data["meta"]["latest_data"] == "2026-10-19" and "SPAD" in data["results"][0]["summary"] and len(asked) == 1

    code, data = ask("inquiries", replies=SITE)
    check_envelope(code, data)
    rows = data["results"]
    assert len({r["inquiry"] for r in rows}) == 44 and len(rows) == 45 and not data["meta"]["partial"]
    assert all(r["title"] and r["occurred"] for r in rows)
    # TAIC's own mismatch is shown, not corrected.
    odd = [r for r in rows if "link_label" in r]
    assert [(r["inquiry"], r["link_label"], r["occurred"]) for r in odd] == [("MO-2022-206", "MO-2022-201", "2022-09-10")]
    assert any("MO-2022-206 is followed by a link labelled MO-2022-201" in w for w in data["meta"]["warnings"])

    code, data = ask("topic", "boating", replies=SITE)
    check_envelope(code, data)
    boats = data["results"][0]
    assert boats["edition"] == 2026 and boats["first_listed"].endswith("in 2015.")
    # The two columns are kept apart, and bullets keep their lines.
    assert boats["problem"].startswith("New Zealand\u2019s maritime rules place no obligations on recreational boat users to demonstrate")
    assert boats["solution"].count("\n\u2022 ") == 3 and "set maximum limits for alcohol" in boats["solution"]
    assert [s["heading"] for s in boats["sections"]][1] == "Why are obligations on recreational boats users important?"
    river = boats["inquiries"][0]  # cited three times
    assert river["inquiry"] == "MO-2009-201" and river["recommendations"] == ["004/11", "005/11"]
    assert len(boats["inquiries"]) == 4

    code, data = ask("topic", "signal", replies=SITE)
    cited = data["results"][0]["inquiries"][0]
    assert cited["recommendation_text"] == ["Safety recommendation 001/26, 002/26, and 003/26 under consideration/implemented/accepted"]
    assert any("order may not match" in w for w in data["meta"]["warnings"])
    code, data = ask("topic", "workers", replies=SITE)
    assert "non-technical skills" in data["results"][0]["solution"]

    code, data = ask("inquiries", "ro-2022-102", replies=SITE)
    assert [r["topic"] for r in data["results"]] == ["Not following rail signal indications", "Technologies to track and to locate"]
    code, data = ask("inquiries", "AO-2099-001", replies=SITE)
    check_envelope(code, data)
    assert code == 0 and data["results"] == [] and "not cited" in data["meta"]["warnings"][0]

    stale = {**SITE, "org.nz/watchlist": INDEX.replace(b"2026", b"2028")}
    assert ask("topic", "boating", replies=stale)[0] == 6
    code, data = ask("inquiries", "MO-2022-201", replies=SITE)
    assert code == 0 and any("MO-2022-206" in w for w in data["meta"]["warnings"])
    seen = []
    code, data = ask("inquiries", replies={**SITE, "/watchlist/" + NAMES[0]: cli.nzfetch.Blocked("challenge")}, seen=seen)
    assert code == 4 and len(seen) == 2

    # One article down: the rest are given and it is named. A search that finds nothing in the rest is not an answer.
    down = {**SITE, "/uploads/road-rail-interface.pdf": cli.nzfetch.FetchError("timed out")}
    code, data = ask("inquiries", replies=down)
    check_envelope(code, data)
    assert code == 0 and data["meta"]["partial"] and len(data["results"]) == 35 and "road-rail" in data["meta"]["skipped"][0]
    code, data = ask("inquiries", "RO-2014-101", replies=down)
    assert code == 5 and data["results"] == []

    for bad in (["topic", "rail"], ["topic", "weather"], ["topic", " "], ["inquiries", "2022-102"], ["inquiries", "--topic", "planes"]):
        code, data = ask(*bad, replies=SITE)
        assert code == 2, (bad, data)
        check_envelope(code, data)
    for site in ({"/uploads/road-rail-interface.pdf": load("recreational-boating-safety.pdf")}, {"/uploads/road-rail-interface.pdf": b"%PDF-1.4 no"},
                 {"/watchlist/road-rail-interface": b"<html></html>"}, {"/watchlist/road-rail-interface": page("a", "b")},
                 {"org.nz/watchlist": b"<html><h1>Watchlist</h1></html>"}):
        code, data = ask("topic", "road-rail", replies={**SITE, **site})
        assert code == 6, (site, data)
    with patch.object(cli.nztime, "now", return_value=datetime(2029, 3, 1, tzinfo=timezone.utc)):
        code, data = ask("topics", replies=SITE)
    assert "check for a newer list" in data["meta"]["warnings"][0]
    check_failures(["topics"], "org.nz/watchlist")
    check_failures(["topic", "boating"], "/uploads/recreational-boating-safety.pdf", SITE)


def main():
    check_fixture()
    print("[PASS] fixture: topics, all five articles, 44 inquiries, mismatch, partial and failures")

    def check(data):
        assert data["results"][0]["problem"] and data["results"][0]["inquiries"]

    return live("the boating topic", ["topic", "boating"], check)


if __name__ == "__main__":
    raise SystemExit(main())
