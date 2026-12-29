#!/usr/bin/env python3
"""Check train fare tables."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/fares.html").read_text()


def check_fixture():
    rows, proof = cli.parse(SAMPLE)
    assert len(rows) == 20 and "Proof" in proof
    assert rows[2]["price_nzd"] is None and rows[2]["price_label"] == "FREE"
    assert rows[5]["journey"] == "one-way" and rows[5]["price_nzd"] == "65"
    assert rows[-3]["price_nzd"] == "59.50" and rows[-3]["train"] == "The Seasider"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: standard, one-way, local and free fares")
    try:
        data = cli.lookup()
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        assert data["meta"]["total"] == len(data["results"]) == 20 and data["meta"]["paging_complete"]
        assert {r["train"] for r in data["results"]} == set(cli.TRAINS.values())
        print("[PASS] live", data["meta"]["total"], "fares")
