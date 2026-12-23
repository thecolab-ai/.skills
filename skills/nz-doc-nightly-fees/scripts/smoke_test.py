#!/usr/bin/env python3
"""Verify trimmed DOC category lists and one live guide."""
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
    f"<url><loc>{url}</loc><lastmod>2026-03-09T14:00:00+13:00</lastmod></url>"
    for url in cli.PAGES.values()) + "</urlset>"


def run(key, pages, expected=0):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli.nzfetch, "fetch_text", side_effect=pages), redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        status = cli.main([key, "--json"])
    data = json.loads(out.getvalue())
    assert status == expected, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith("https://www.doc.govt.nz/")
    if expected:
        assert data["error"]["code"] == status and data["results"] == []
    return data


def fixture():
    for key, page in PAGES.items():
        doc = run(key, [XML, page])
        meta = doc["meta"]
        assert meta["latest_data"].endswith("+13:00") and meta["paging_complete"]
        assert not meta["partial"] and meta["total"] == meta["returned"] == len(cli.GROUPS[key]), meta
        rows = {r["category"]: r["rates"] for r in doc["results"]}
        if key == "hut":
            assert "5–17 years): $6.25 per night" in rows["Serviced huts"]["Camping at hut"][1]
            assert rows["Standard huts"]["Camping at hut"] == ["Free"]
            assert "vary" in rows["Individually priced huts"]["Category"][0]
        else:
            assert "two adults" in meta["conditions"][1]
            assert "$20-28 per night" in rows["Serviced campsites"]["Powered sites"][0]
            assert "$5 to $10" in rows["Standard campsites"]["Powered sites where available"][1]
            assert rows["Basic campsites"]["Category"] == ["Free"]


if __name__ == "__main__":
    fixture()
    print("[PASS] DOC category fixtures")
    data = cli.lookup(["hut"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif "error" in data:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(6)
    else:
        meta = data["meta"]
        print("[PASS] live", meta["returned"], "of", meta["total"], meta["latest_data"], meta["warning"])
