#!/usr/bin/env python3
"""Check branch layouts and one live after-hours exception."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGES = {p.stem: p.read_text(encoding="utf-8") for p in (ROOT / "tests/fixtures").glob("*.html")}
XML = "<urlset>" + "".join(
    f"<url><loc>{cli.BASE}{key}/</loc><lastmod>2026-03-09T14:00:00.200Z</lastmod></url>"
    for key in cli.BRANCHES) + "</urlset>"


def run(key, pages, expected=0):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli, "fetch_text", side_effect=pages), redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        status = cli.main([key, "--json"])
    data = json.loads(out.getvalue())
    assert status == expected, (key, data.get("error"))
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith("https://www.gorentals.co.nz/")
    if expected:
        assert data["error"]["code"] == status and data["results"] == []
    return data


def fixture():
    rows = {}
    for key, page in PAGES.items():
        doc = run(key, [XML, page])
        meta = doc["meta"]
        assert meta["latest_data"].endswith(".200Z") and meta["paging_complete"]
        row, = doc["results"]
        assert row["address"].startswith("12 Test Street") and "7 days" in row["office_hours"]
        rows[key] = row
    assert "07:15" in rows["auckland-airport"]["shuttle_hours"]
    assert "01:30 pick-up" in rows["auckland-airport"]["pickup_and_dropoff"]
    assert rows["auckland-city"]["shuttle_hours"] is None
    assert "only" in rows["auckland-city"]["pickup_and_dropoff"]
    assert "arrangement" in rows["greymouth"]["after_hours"][0]
    assert "check in online" in rows["waiheke"]["after_hours"][0]
    assert "key drop box" in rows["wellington"]["after_hours"][1]
    assert "6:15pm" in rows["invercargill-airport"]["after_hours"][0]
    assert "18 hours" in rows["invercargill-airport"]["after_hours"][1]


if __name__ == "__main__":
    fixture()
    print("[PASS] branch fixtures")
    data = cli.lookup(["invercargill-airport"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif "error" in data:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(6)
    else:
        print("[PASS] live", data["results"][0]["pickup_and_dropoff"], data["meta"]["latest_data"])
