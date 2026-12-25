#!/usr/bin/env python3
"""Check both price tables offline and one live evening lookup."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
TERMS, VIEW, HOME = [(ROOT / "tests/fixtures" / (key + ".html")).read_text(encoding="utf-8")
                     for key in ("terms", "evening", "home")]


def run(terms=TERMS, view=VIEW, home=HOME, expected=0, args=()):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli.nzfetch, "fetch_text", side_effect=[terms, view, home]), redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 3, 1, 21, tzinfo=timezone.utc)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data.get("error")
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.HOME)
    if expected:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixture():
    doc = run()
    meta = doc["meta"]
    row, = doc["results"]
    assert meta["prices_returned"] == 10 and meta["paging_complete"] and not meta["partial"]
    assert meta["latest_data"].endswith("04:15:00.000Z") and row["last_night_ashore"] == 293
    assert row["prices_nzd"]["Premium"]["Adult"] == "69.00" and row["start_local"] == "7:35pm"
    assert row["prices_nzd"]["General"]["Children under 5 are free"] == "0.00"
    assert "16+" in row["supervision"] and row["doors_open_approximately_minutes_before"] == 25


if __name__ == "__main__":
    fixture()
    print("[PASS] viewing and ticket fixtures")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif "error" in data:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(6)
    else:
        meta = data["meta"]
        assert meta["prices_returned"] > 0
        print("[PASS] live", meta["source_url"], meta["prices_returned"], meta["skipped"])
