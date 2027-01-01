#!/usr/bin/env python3
"""Check published totals and date labels offline, then read the live schedule."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/levies.html").read_text(encoding="utf-8")


def run(page=PAGE, expected=0, args=()):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli.nzfetch, "fetch_text", side_effect=[page]):
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        data = cli.lookup(list(args))
    assert data.get("error", {}).get("code", 0) == expected, data.get("error")
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def fixture():
    doc = run()
    m = doc["meta"]
    assert m["returned"] == m["total"] == 8 and m["paging_complete"] and not m["partial"]
    assert m["latest_data"].endswith("03:05:00+12:00") and "stale" in str(m["warnings"])
    assert "do not include" in m["gst"] and "invoiced separately" in m["collection"]
    rows = doc["results"]
    assert rows[0]["total"] == "NZ$25.07" and rows[3]["mpi_biosecurity"] == "Nil"
    assert rows[6]["period"] == "Levy rates from 1 July 2027" and rows[6]["customs"] == "NZ$7.20"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif "error" in data:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(6)
    else:
        meta = data["meta"]
        assert meta["returned"] and meta["periods"]
        print("[PASS] live", meta["periods"], meta["returned"], meta["skipped"])
