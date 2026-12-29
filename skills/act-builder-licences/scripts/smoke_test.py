#!/usr/bin/env python3
"""Check builder conditions, repeated classes and one live licence."""
import json
from datetime import datetime, timezone
from pathlib import Path

import cli

DIR = Path(__file__).resolve().parents[1] / "tests/fixtures"
VIEW = json.loads((DIR / "view.json").read_text())
ROWS = json.loads((DIR / "builders.json").read_text())
NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def fixtures():
    assert cli.check_view(VIEW, NOW) == "2026-12-22T19:06:42+00:00"
    active, = cli.parse(ROWS[1:2], "200697", 1)
    assert active["licence_status"] == "Active" and active["description"] == "Class B"
    assert "unlimited height" in active["class_condition"] and "demolition" in active["endorsement"]
    pair = cli.parse(ROWS[-2:], "1972639", 2)
    assert [r["expiry_date"] for r in pair] == ["2017-11-25", "2026-12-08"]
    assert all(r["licence_status"] == "Expired" for r in pair)


def main():
    fixtures()
    print("[PASS] fixture conditions, endorsements and multiple classes")
    data = cli.lookup(["200213023", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["results"] and all(r["occupation"] == "Builder" for r in data["results"])
    print("[PASS] live", data["meta"]["latest_data"], data["results"][0]["description"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
