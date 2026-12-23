#!/usr/bin/env python3
"""Check CKAN records and a live monthly snapshot."""
import json
from pathlib import Path

import cli

FILE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"


def sample():
    return json.loads(FILE.read_text(encoding="utf-8"))


def fixtures():
    rows = cli.parse(sample())
    assert len(rows) == 3 and rows[0]["month"] == "2024-10"
    assert rows[1]["unknown_modes"] == ["Regional bus"]
    assert rows[1]["boardings"]["Regional bus"] is None
    assert rows[2]["boardings"]["V/Line coach"] == 121320
    print("[PASS] fixture three months including malformed count")


if __name__ == "__main__":
    fixtures()
    try:
        feed = cli.nzfetch.fetch_json(cli.URL, timeout=10, allowed_hosts={"opendata.transport.vic.gov.au"})
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        history = cli.parse(feed)
        assert len(history) >= 102 and history[0]["month"] == "2018-01"
        print("[PASS] live DTP months", len(history), "through", history[-1]["month"])
