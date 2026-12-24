#!/usr/bin/env python3
"""Check real sample rows and one date inside the published coverage."""
from datetime import date, datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
META, PAGE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
ARGS = ["--zone", "4000852", "--date", "2027-01-14", "--json"]


def fixture(page=PAGE, meta=META, args=ARGS, now=date(2026, 12, 24), code=0):
    with patch.object(cli, "fetch", side_effect=[meta, page]):
        data = cli.lookup(args, today=now)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"].startswith(cli.CATALOG)
    assert data["meta"]["retrieved_at"].endswith("Z")
    return data


def fixtures():
    data = fixture()
    m = data["meta"]
    assert m["latest_data"] == "2026-12-15" and m["coverage_to"] == "2027-03-31"
    assert m["returned"] == m["total"] == 16 and m["paging_complete"] and not m["partial"]
    assert "0 = not available" in m["scale"] and "5 is high occupancy" in m["scale"]
    assert data["results"] == PAGE["results"]
    assert data["results"][0]["hour"] == 7 and data["results"][0]["occupancy_pred"] == 0
    assert data["results"][1]["occupancy_pred"] == 4


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture")
    today = datetime.now(cli.BRISBANE).date()
    try:
        first, last, _ = cli.coverage(cli.fetch(cli.CATALOG), today)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP]", exc)
        raise SystemExit(0)
    day = max(first, today)
    if day.day <= 12:
        day = day.replace(day=13)
    if day > last:
        print("[SKIP] no remaining unambiguous date")
        raise SystemExit(0)
    data = cli.lookup(["--zone", "4000852", "--date", str(day)])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
        else:
            print("[FAIL]", data["error"])
            raise SystemExit(1)
    else:
        assert data["results"] and not data["meta"]["partial"]
        assert all(r["date"] == str(day) and r["mobile_zone"] == "4000852" for r in data["results"])
        print("[PASS] live", day, data["meta"]["returned"], "hours")
