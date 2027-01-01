#!/usr/bin/env python3
"""Check reduced site records and the live Caltex finder."""
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
EDIT = datetime.now(timezone.utc).isoformat()
SAMPLE = (ROOT / "tests/fixtures/finder.html").read_text(encoding="utf-8").replace("EDIT", EDIT)


def fixtures():
    with patch.object(cli, "MIN_SITES", 3), patch.object(cli, "fetch_text", return_value=SAMPLE):
        data = cli.read(["--query", "sample pa"])
        matched = cli.read(["--service", "LPG bottle fill", "--service", "trailer hire"])
        trucks = cli.read(["--kind", "truck-stop"])
    assert data["meta"]["returned"] == 2 and data["meta"]["latest_data"] == EDIT
    station, truck = data["results"]
    assert station["address"] != truck["address"] and truck["listed_services"] == []
    assert matched["results"] == [station] and station["weekly_hours"]["Wednesday"] == "7am - 6pm"
    assert trucks["meta"]["closure_notices_returned"] == 1
    closed = trucks["results"][1]
    assert closed["closure_notice"] == "Temporarily closed" and closed["weekly_hours"] is None


def main():
    fixtures()
    print("[PASS] fixture shared names, closure and combined services")
    data = cli.read(["--service", "LPG bottle fill"])
    if "error" in data:
        err = data["error"]
        if err["code"] in (4, 5):
            print("[SKIP]", err["message"])
            return 0
        print("[FAIL]", err["message"])
        return 1
    assert data["results"] and all("LPG bottle fill" in r["listed_services"] for r in data["results"])
    print("[PASS] live finder", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
