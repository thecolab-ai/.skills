#!/usr/bin/env python3
"""Check pricing layouts and the live dining page."""
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/packages.html").read_text()


def check_fixture():
    with patch.object(cli.nzfetch, "fetch_text", return_value=SAMPLE):
        data = cli.lookup(cli.BASE + cli.PAGES["luge"][0] + "/", "luge", "")
    first, second = data["results"]
    assert first["package"] == "Gondola + 3 Luge Rides" and first["prices_nzd"]["Adult"] == "50.50"
    assert second["prices_nzd"]["Family of 4"] == "130"
    assert "peak holiday" in data["meta"]["conditions"][-1]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture family and individual prices")
    try:
        data = cli.lookup(cli.BASE + cli.PAGES["dining"][0] + "/", "dining", "")
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert len(data["results"]) == data["meta"]["total"] > 0
        assert any("Family of 4" in r["prices_nzd"] for r in data["results"])
        print("[PASS] live dining", len(data["results"]), "packages")
