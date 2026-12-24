#!/usr/bin/env python3
"""Check quarterly dwelling loan sizes."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/sizes.html"
    page = path.read_text(encoding="utf-8")
    history, meta = cli.parse_page(page, "owner", date(2026, 12, 23))
    assert history[meta["latest_data"]][0] == "736.0"
    assert history["2026-03"][1] == "861.0"
    return page


def main():
    check_fixtures()
    print("[PASS] fixture owner occupier national and state sizes")
    result = cli.lookup(["investor"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(result["results"]) == result["meta"]["total"] == 9
    print("[PASS] live ABS investor loan sizes", result["meta"]["latest_data"], "9 rows including national")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
