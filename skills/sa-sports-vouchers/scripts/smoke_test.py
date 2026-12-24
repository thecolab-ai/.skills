#!/usr/bin/env python3
"""Exercise the provider directory with synthetic data and one live request."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = json.loads((ROOT / "tests/fixtures/providers.json").read_text())


def invoke(*args, page=PAGE, code=0):
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[page]):
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"].startswith("https://" + cli.HOST)
    assert data["meta"]["retrieved_at"].endswith("Z") and "latest_data" not in data["meta"]
    if code:
        assert data["results"] == []
    return data


def fixtures():
    data = invoke("--activity", "CRICKET", "--location", "5001")
    assert data["meta"]["total"] == 5 and data["meta"]["returned"] == 2
    assert data["meta"]["paging_complete"] and not data["meta"]["partial"]
    first, second = data["results"]
    assert first == second and first["locations"] == ["Sample SA 5000", "North Sample SA 5001"]
    assert invoke("--name", "racquets")["results"][0]["locations"] == []
    assert invoke("--location", "east")["results"][0]["activity"] is None
    music = invoke("--activity", "music")
    assert music["meta"]["unknown_activity"] == 1 and music["meta"]["partial"]
    assert music["results"][0]["provider"] == "Model Ensemble"


if __name__ == "__main__":
    fixtures()
    print("[PASS] multiple locations, repeated labels and unknown fields")
    data = cli.lookup(["--activity", "Netball"])
    if "error" in data and data["error"]["code"] in (4, 5):
        print("[SKIP] live", data["error"])
    else:
        assert data["results"] and all("netball" in r["activity"].lower() for r in data["results"])
        m = data["meta"]
        print("[PASS] live", m["returned"], "of", m["total"], "skipped", m["skipped_count"],
              "unknown activity", m["unknown_activity"])
