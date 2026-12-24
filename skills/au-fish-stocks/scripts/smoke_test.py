#!/usr/bin/env python3
"""Check a trimmed multi-stock report and probe another species."""
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()


def check_fixture():
    with patch.object(cli.nzfetch, "fetch_text", return_value=SAMPLE):
        data = cli.lookup(["barramundi", "--stock", "south-east"])
    assert data["meta"]["total"] == 9 and data["meta"]["latest_data"] == "2023-06"
    assert "undefined" in data["meta"]["warning"]
    one, = data["results"]
    assert one["stock_status"] == "Negligible" and one["indicators"] == "Catch"


if __name__ == "__main__":
    check_fixture()
    live = cli.lookup(["snapper", "--stock", "shark bay"])
    if live.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", live["error"]["message"])
    else:
        assert live["results"] and live["meta"]["species"] == "Snapper", live
        print("[PASS] fixture and live stocks", live["meta"]["returned"], "/", live["meta"]["total"])
