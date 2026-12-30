#!/usr/bin/env python3
"""Check the NSW public preschool list and its four groups."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests" / "fixtures" / "preschools.html").read_text(encoding="utf-8")


def fixture(*args, page=PAGE, now=datetime(2026, 12, 23)):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "read_page", return_value=page):
        clock.now.return_value = now
        return cli.lookup([*args, "--json"])


def check():
    data = fixture()
    assert data["meta"]["latest_data"] == "2026-12-14"
    assert data["meta"]["total"] == len(data["results"]) == 11 and not data["meta"]["partial"]
    west, remote = fixture("--name", "Dubbo")["results"]
    assert west["group"] == cli.GROUPS["community"] and west["school_url"].endswith("/about-us/preschool")
    assert remote["program_url"].endswith(cli.DISTANCE) and remote["school_url"] is None
    assert fixture("--group", "other")["meta"]["returned"] == 4
    assert fixture("--name", "DJANANGMUM")["results"][0]["school_url"].endswith("/djanangmum-preschool")
    assert fixture("--group", "designated", "--name", "goondi")["results"][0]["name"].startswith("Walgett")


if __name__ == "__main__":
    check()
    print("[PASS] fixture group labels, name filters and distance services")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
        else:
            print("[FAIL]", error["message"])
            raise SystemExit(error["code"])
    else:
        meta = data["meta"]
        assert meta["returned"] == len(data["results"]) > 0
        assert meta["returned"] + meta["skipped_count"] == meta["total"]
        assert {r["group"] for r in data["results"]} == set(cli.GROUPS.values())
        print("[PASS] live", meta["latest_data"], meta["returned"], "of", meta["total"], "listings")
