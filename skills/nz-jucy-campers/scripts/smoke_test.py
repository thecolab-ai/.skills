#!/usr/bin/env python3
"""Check the trimmed fleet example and public directory."""
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
INDEX = f"""<urlset><url><loc>{cli.URL}</loc>
<lastmod>2026-11-16T03:50:54+00:00</lastmod></url></urlset>"""
PAGE = (ROOT / "tests/fixtures/cards.html").read_text(encoding="utf-8")


def run(page, code=0, index=INDEX, args=()):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli.nzfetch, "fetch_text", side_effect=[index, page]):
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        data = cli.lookup(list(args))
    assert data.get("error", {}).get("code", 0) == code, data.get("error")
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] in (cli.URL, cli.INDEX)
    if code:
        assert data["results"] == []
    return data


def fixture():
    doc = run(PAGE)
    m = doc["meta"]
    assert m["total"] == m["returned"] == 2 and m["paging_complete"] and not m["partial"]
    assert m["latest_data"] == "2026-11-16T03:50:54+00:00"
    a, b = doc["results"]
    assert a["sleeps_people"] == 3 and a["model_url"].endswith("/jucy-chaser")
    assert a["listed_features"] == ["Sleeps 3", "Self-contained", "Shower", "240V battery"]
    assert b["model"] == "Chill'd 2 Berth Cloudbreak" and "Self-contained" not in b["listed_features"]


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture")
    doc = cli.lookup([])
    if "error" in doc:
        code = doc["error"]["code"]
        print("[SKIP]" if code in (4, 5) else "[FAIL]", doc["error"]["message"])
        raise SystemExit(0 if code in (4, 5) else code)
    m = doc["meta"]
    assert len(doc["results"]) == m["total"] - m["skipped_count"] > 0
    print("[PASS] live", m["returned"], "models,", m["skipped_count"], "skipped")
