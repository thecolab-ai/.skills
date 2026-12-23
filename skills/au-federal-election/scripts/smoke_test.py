#!/usr/bin/env python3
"""Check an anonymised division and the full national download."""
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "bean.csv"


def check_fixture():
    text = SAMPLE.read_text(encoding="utf-8")
    with patch.object(cli, "SEATS", {"ACT": 1}):
        timestamp, seats = cli.parse_results(text)
        assert timestamp == "2025-06-16T10:38:41"
        assert len(seats) == 1 and seats[0]["division"] == "Bean"
        winner, other = seats[0]["candidates"]
        assert winner["elected"] and winner["party_code"] == "ALP"
        assert winner["votes_by_type"]["postal"] == 3665
        assert (winner["tcp_votes"], other["tcp_votes"]) == (51700, 51000)


def main():
    check_fixture()
    print("[PASS] fixture: Bean vote types and election flags")
    try:
        data = cli.run(["results"])
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
        return
    seats = data["results"]
    assert len(seats) == 150
    seat = next(s for s in seats if s["division"] == "Melbourne")
    assert [c["tcp_votes"] for c in seat["candidates"]] == [51663, 45785]
    print("[PASS] live: 150 divisions and Melbourne finalist totals")


if __name__ == "__main__":
    main()
