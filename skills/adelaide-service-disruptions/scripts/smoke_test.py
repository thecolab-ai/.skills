#!/usr/bin/env python3
"""Check real extracts and the full live disruption listing."""
import argparse
from datetime import datetime
from pathlib import Path

import cli

DIR = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (DIR / "index.html").read_text()
NOTICE = (DIR / "w1.html").read_text()
NOW = datetime(2026, 12, 23, 22, tzinfo=cli.ZoneInfo(cli.ZONE))


def fixtures():
    args = argparse.Namespace(route=None, text=None)
    data = cli.index(PAGE, args, NOW, {})
    assert data["meta"]["listed_counts"] == {"current": 3, "future": 1}
    assert data["results"][0]["routes"][0] == "171"
    assert data["results"][2]["slug"] is None and data["results"][2]["end_date"] is None
    notice, = cli.detail(NOTICE, NOW, {})["results"]
    assert notice["title"] == data["results"][-1]["title"]
    assert "Stop W2" in notice["notice_lines"][1]
    print("[PASS] fixture listing, route and update")


if __name__ == "__main__":
    fixtures()
    result = cli.run(["--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert result["meta"]["total"] == len(result["results"]) > 0
    print("[PASS] live Adelaide listings", result["meta"]["listed_counts"])
