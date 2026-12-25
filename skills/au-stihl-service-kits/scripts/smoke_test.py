#!/usr/bin/env python3
"""Check reduced STIHL data and one live service kit."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
LINKS = (ROOT / "tests/fixtures/links.xml").read_text()
KIT = (ROOT / "tests/fixtures/kit.html").read_text()


def invoke(*args, pages=(LINKS, KIT), expected=0):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=pages):
        doc = cli.lookup(list(args))
    assert doc.get("error", {}).get("code", 0) == expected, doc
    assert doc["meta"]["source_url"].startswith(cli.ROOT) and doc["meta"]["retrieved_at"].endswith("Z")
    return doc


def fixtures():
    assert [r["kit"] for r in invoke()["results"]] == ["7", "37"]
    doc = invoke("37")
    row, = doc["results"]
    assert doc["meta"]["verified_links"] == 2 and doc["meta"]["latest_data"] is None
    assert row["part_number"] == "42410074101" and row["price_aud"] == "35.20"
    note, = row["machine_number_notes"]
    assert "BG 86 (machine number > 290871694)" in note and "> 291051831" in note


if __name__ == "__main__":
    fixtures()
    print("[PASS] reduced kit and sitemap")
    doc = cli.lookup(["12"])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    elif "error" in doc or doc["meta"]["partial"]:
        print("[FAIL] live", doc.get("error", doc["meta"]))
        raise SystemExit(1)
    else:
        print("[PASS] live kit 12 part", doc["results"][0]["part_number"])
