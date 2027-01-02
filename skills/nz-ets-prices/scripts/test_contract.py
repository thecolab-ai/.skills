#!/usr/bin/env python3
"""Offline checks of NZU price lookups, dates, gaps and failures."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402
from offline import ROOT, ask, cli, network_errors, saved  # noqa: E402

FILES = {cli.SPOT: saved("spotprices.csv"), cli.MONTHLY: saved("monthly.csv"), cli.TRADES: saved("trades.csv")}


def check():
    latest = ask(FILES, "latest")
    assert latest["results"] == [{"date": "2026-12-10", "price": 49.0, "unit": "NZD per NZU", "series": "spot"}]
    assert latest["meta"]["latest_data"] == "2026-12-10" and latest["meta"]["days_since_latest"] == 20
    assert not any("STALE" in n for n in latest["meta"]["notes"])
    assert any("STALE" in n for n in ask(FILES, "latest", today="2027-03-01")["meta"]["notes"])

    exact = ask(FILES, "on", "2026-12-08")
    assert exact["meta"]["exact_match"] and exact["results"][0]["price"] == 48.0
    near = ask(FILES, "on", "2026-12-05")
    assert not near["meta"]["exact_match"]
    assert [(r["date"], r["match"]) for r in near["results"]] == [
        ("2026-12-02", "last recorded before"), ("2026-12-07", "first recorded after")]
    assert [r["match"] for r in ask(FILES, "on", "2009-01-01")["results"]] == ["first recorded after"]
    assert "stops at 2026-12-10" in str(ask(FILES, "on", "2026-12-20")["meta"]["notes"])
    ask(FILES, "on", "2027-01-05", code=2)

    span = ask(FILES, "history", "--from", "2026-12-02", "--to", "2026-12-08")
    assert [r["date"] for r in span["results"]] == ["2026-12-02", "2026-12-07", "2026-12-08"]
    cut = ask(FILES, "history", "--limit", "2")
    assert cut["meta"]["truncated"] and [r["date"] for r in cut["results"]] == ["2026-12-08", "2026-12-10"]
    empty = ask(FILES, "history", "--from", "2026-12-20", "--to", "2026-12-25")
    assert empty["results"] == [] and empty["meta"]["total"] == 0 and "stops at" in str(empty["meta"]["notes"])
    assert "No records in that period" in ask(FILES, "history", "--from", "2026-12-20", text=True)

    months = ask(FILES, "monthly", "--from", "2026-11-20", "--to", "2026-12-02")
    assert [(r["month"], r["price"]) for r in months["results"]] == [("2026-11", 48.78), ("2026-12", 48.27)]
    assert not months["meta"]["partial"]  # the 15th is a label, so it may be ahead of today
    assert not ask(FILES, "monthly", today="2026-12-05")["meta"]["partial"]

    trades = ask(FILES, "trades")
    assert trades["meta"]["total"] == 8 and trades["results"][-1]["traded_at"] == "2026-12-10 16:41:00"
    futures = ask(FILES, "trades", "--product", "CP-NZU (F)")["results"]
    assert len(futures) == 2 and all(r["off_market"] for r in futures)
    assert "CP-NZU" in ask(FILES, "trades", "--product", "NZU", code=2)["error"]["message"]

    # One odd record is left out and named. The rest still answer.
    odd = {**FILES, cli.SPOT: FILES[cli.SPOT] + "2026-12-11,\n2026-12-12,9999\nnonsense,50\n2027-06-01,50\n2026-12-13\n"}
    part = ask(odd, "latest")
    assert part["meta"]["partial"] and part["meta"]["skipped_count"] == 5 and part["results"][0]["date"] == "2026-12-10"
    assert "2026-12-11" in part["meta"]["skipped"][0]
    assert "PARTIAL: 5" in ask(odd, "latest", text=True)
    ask({cli.SPOT: "date,price\n"}, "latest", code=6)
    ask({cli.SPOT: "date,price\nx,y\n"}, "latest", code=6)
    ask({cli.SPOT: "day,price\n2026-12-10,49\n"}, "latest", code=6)
    for bad in (("on", "10-12-2026"), ("on", "2026-02-30"), ("history", "--from", "2026-12-02", "--to", "2026-12-01"),
                ("history", "--limit", "0"), ("trades", "--product", ""), ("nope",), ("latest", "--fr", "x")):
        ask(FILES, *bad, code=2)
    network_errors({cli.SPOT: FILES[cli.SPOT]}, "latest")
    network_errors({cli.TRADES: FILES[cli.TRADES]}, "trades")


if __name__ == "__main__":
    check()
    raise SystemExit(run_contract_test(ROOT))
