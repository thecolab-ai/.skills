#!/usr/bin/env python3
"""Check approved club labels then fetch a single live search."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = json.loads((ROOT / "tests/fixtures/clubs.json").read_text())


def invoke(*args, term="Example", page=PAGE, code=0):
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[page]):
        data = cli.lookup([term, *args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    m = data["meta"]
    assert m["source_url"].startswith("https://" + cli.HOST) and m["retrieved_at"].endswith("Z")
    assert "latest_data" not in m
    if code:
        assert data["results"] == []
    return data


def fixtures():
    data = invoke()
    first, second = data["results"]
    assert first["name"] == "Example's Swim & Dive" and first["sports"] == ["Swimming Lessons", "Swimming"]
    assert first["season"] == "All year" and first["kidsport"] == "Approved"
    assert second["suburb"] is None and second["local_government"] == "Sample, Shire of"
    assert data["meta"]["paging_complete"] and data["meta"]["returned"] == 2


if __name__ == "__main__":
    fixtures()
    print("[PASS] name encoding, sports, season and blank locality")
    data = cli.lookup(["Perth"])
    if "error" in data and data["error"]["code"] in (4, 5):
        print("[SKIP] live", data["error"])
    else:
        assert data["results"] and all(r["kidsport"] == "Approved" for r in data["results"])
        m = data["meta"]
        print("[PASS] live Perth", m["returned"], "of", m["total"], "next", m["next_page"],
              "skipped", m["skipped_count"])
