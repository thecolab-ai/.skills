#!/usr/bin/env python3
"""Check recruiting and closed courses in the same service."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/navy.html").read_text(encoding="utf-8")


def sample(*args, page=PAGE, day="2026-12-24"):
    with patch.object(cli, "read_source", return_value=page):
        return cli.lookup(["navy", *args], day)


def fixtures():
    result = sample()
    recruiting, empty, closed = result["results"]
    assert result["meta"]["total"] == 3 and not result["meta"]["partial"]
    assert recruiting["applications_from"] == "2026-05" and recruiting["applications_to"] == "2027-01"
    assert recruiting["course_start"] == "2027-08-23" and recruiting["closing_soon"]
    assert empty["roles"] is None and not empty["closing_soon"]
    assert closed["applications_closed"] and closed["selection_confirmed"] == "2026-07"
    assert closed["applications_to"] is None and "suitability" in closed["course_note"]
    assert closed["roles"][2]["note"].startswith("Selection board closed")
    assert sample("--role", "PILot")["results"] == [closed]
    assert sample("--role", "not a role")["error"]["code"] == 2


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: recruiting, unspecified roles and closed intakes")
    data = cli.lookup(["navy"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
        else:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
    else:
        meta = data["meta"]
        assert meta["returned"] == len(data["results"]) > 0
        assert meta["paging_complete"] and meta["total"] >= meta["returned"]
        print("[PASS] live Navy courses", meta["returned"], "skipped", meta["skipped"])
