#!/usr/bin/env python3
"""Check both ticket layouts and the published check-in conditions."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
TERMS, FAQ, IND, FAMILY = [(ROOT / "tests/fixtures" / (key + ".html")).read_text(encoding="utf-8")
                           for key in ("terms", "faq", "individual", "family")]


def run(terms=TERMS, faq=FAQ, ind=IND, family=FAMILY, expected=0, args=()):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli.nzfetch, "fetch_text", side_effect=[terms, faq, ind, family]), redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data.get("error")
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if expected:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixture():
    doc = run()
    meta = doc["meta"]
    fares, family = doc["results"]
    assert meta["prices_returned"] == 3 and meta["paging_complete"] and not meta["partial"]
    assert fares["prices_nzd"] == {"Adult": "189", "Child": "99"} and fares["valid_through"] == "2027-09-30"
    assert family["prices_nzd"] == {"2 Adults, 2 Children (5-15yrs)": "490"}
    assert meta["ordinary_trip_details"]["First / Last Trip"] == "8.30am / 3pm"
    rules = meta["conditions"]
    assert rules["self_drive_minutes_before"] == 25 and rules["shuttle_minutes_before"] == 40
    assert "Under 11" in rules["supervision"] and "1.3 m" in rules["height"] and "Christmas" in rules["days"]


if __name__ == "__main__":
    fixture()
    print("[PASS] pass and check-in fixtures")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif "error" in data:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(6)
    else:
        meta = data["meta"]
        assert meta["ordinary_trip_details"] and meta["conditions"]["self_drive_minutes_before"]
        print("[PASS] live", meta["source_url"], meta["prices_returned"], meta["skipped"])
