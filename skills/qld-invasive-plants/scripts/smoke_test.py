#!/usr/bin/env python3
"""Verify trimmed profile cards and a live common name lookup."""
from datetime import date
import json
from pathlib import Path

import cli

PAGES = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["pages"]
DAY = date(2026, 12, 23)


def fixture():
    rows = []
    for section, page in zip(cli.DIRECTORIES, PAGES):
        profiles, skipped, info = cli.parse(page, section, DAY)
        assert not skipped and info["updated"] == "2026-06-11" and len(info["schedules"]) == 2
        rows.extend(profiles)
    assert len(rows) == 5
    assert rows[0]["scientific_name"] == "Eichhornia azurea"
    assert rows[1]["scientific_name"] == "Striga spp."
    assert "(bitou bush)" in rows[2]["scientific_name"] and "(boneseed)" in rows[2]["scientific_name"]
    assert rows[3]["scientific_name"] == "Pontederia crassipes (formerly Eichhornia crassipes)"
    assert rows[4]["common_name"] == "African lovegrass"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture scientific labels and groups")
    doc = cli.lookup(["lantana"])
    if "error" in doc:
        skip = doc["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", doc["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert doc["results"] and all(r["scientific_name"] and r["profile"] for r in doc["results"])
    print("[PASS] live profiles", doc["meta"]["latest_data"], doc["meta"]["total"],
          "skipped", doc["meta"]["skipped_count"])
