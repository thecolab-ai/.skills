#!/usr/bin/env python3
"""Check sample and fresh fish catalogue."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()


def check_fixture():
    rows, meta = cli.parse(SAMPLE, "fresh-fish")
    assert len(rows) == meta["total"] == 2 and not meta["partial"]
    assert rows[0]["price"] == "$10.50" and rows[0]["regular_price"] == "$12.00"
    assert rows[0]["stock_label"] == "Out of stock" and rows[0]["weight_label"] == "per 0.5 kg"
    assert rows[1]["price"] == "$4.00" and rows[1]["as_low_as"] == "$3.00"
    assert rows[1]["stock_label"] is None and rows[1]["weight_label"] is None


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture")
    try:
        rows, meta = cli.fetch("fresh-fish")
        if rows:
            assert rows[0]["price"].startswith("$")
        else:
            assert meta["total"] == 0 and "No products listed" in meta["note"]
        print("[PASS] fresh fish", len(rows), "of", meta["total"], "skips", meta["skipped_count"])
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
