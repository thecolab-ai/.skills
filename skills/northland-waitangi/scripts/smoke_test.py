#!/usr/bin/env python3
"""Check dates, conditions and seasonal schedules."""
from datetime import date
from pathlib import Path
import cli


def fixture(key):
    path = Path(__file__).resolve().parents[1] / "tests/fixtures" / (key + ".html")
    return path.read_text(encoding="utf-8")


if __name__ == "__main__":
    assert len(cli.prices(fixture("prices"), date(2021, 1, 1))[0]) == 3
    assert len(cli.hours(fixture("hours"))[0]) == 8
    print("[PASS] fixtures")
    for key in cli.URLS:
        data = cli.lookup([key])
        if "error" in data:
            if data["error"]["code"] in (4, 5):
                print("[SKIP]", data["error"]["message"])
                raise SystemExit(0)
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
        assert len(data["results"]) == data["meta"]["total"] > 0
        print("[PASS] live", key, data["meta"]["total"])
