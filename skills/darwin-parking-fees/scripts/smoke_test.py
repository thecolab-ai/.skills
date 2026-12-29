#!/usr/bin/env python3
"""Check both schedules against trimmed tables, then live."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGES = {mode: (ROOT / "tests/fixtures" / (mode + ".html")).read_text() for mode in ("on", "off")}


def fixture(mode, *args, page=None, code=0):
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGES[mode] if page is None else page):
        data = cli.lookup([mode + "-street", *args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    if code != 2:
        assert data["meta"]["source_url"].endswith(mode + "-street-parking-fees")
    assert data["meta"]["retrieved_at"].endswith("Z")
    return data


def fixtures():
    a, b, c = fixture("on")["results"]
    assert a["rates"] == ["$3.30 per hour (weekdays)", "$2.00 per hour (Sat)"]
    assert a["paid_period"].endswith("Sat 8.00am - 2.00pm")
    assert b["limit"] == "Three (3) hours" and b["ticket_valid_in"] == "Zone B and C"
    assert c["rates"] == ["$2.00 per hour/ $10.00 MAX all day"]
    data = fixture("off")
    assert data["meta"]["total"] == 9 and not data["meta"]["partial"]
    assert "No re-entry" in data["meta"]["conditions"][1]
    parks = data["results"]
    assert parks[3]["rates"] == ["$5.10 per day"] and parks[4]["rates"] == ["$5.50 per day"]
    dragon, west = parks[-2:]
    assert dragon["paid_period"] == west["paid_period"] == "Monday to Friday 8am - 5pm"
    assert dragon["rates"][1] == "$1.60 per hour" and "Sunday Nights Free" in west["rates"][2]
    assert west["opening_hours"] == "6am - 7pm, 7 days" and "2.35" in west["max_height"]
    assert fixture("off", "--name", "MITCHELL")["results"] == parks[2:4]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture")
    for mode in PAGES:
        data = cli.lookup([mode + "-street"])
        if "error" in data:
            if data["error"]["code"] in (4, 5):
                print("[SKIP]", data["error"]["message"])
                break
            print("[FAIL]", data["error"])
            raise SystemExit(1)
        m = data["meta"]
        assert m["returned"] == m["total"] == len(data["results"]) > 0
        print("[PASS] live", mode, m["returned"])
