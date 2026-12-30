#!/usr/bin/env python3
"""Check an anonymised directory extract and all live panels."""
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/directory.html").read_text()


def fixtures():
    with patch.object(cli, "REGIONS", ("Southland",)):
        (fixed, mobile), _, _ = cli.parse(SAMPLE)
    assert not fixed["mobile"] and fixed["address"] == "Example Arcade"
    assert fixed["listing"][4:6] == ["Driver licensing", "10am - 2pm"]
    assert mobile["mobile"] and mobile["listing"][0] == "Appointment required"
    assert mobile["listing"][-4:] == ["2026", "13 Nov", "2027", "23 Feb"]


def main():
    fixtures()
    print("[PASS] fixture separate licensing hours, appointment and visit years")
    data = cli.read(["--region", "Southland"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert all(r["region"] == "Southland" for r in data["results"]) and data["meta"]["paging_complete"]
    print("[PASS] live national AA directory and regional filter")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
