#!/usr/bin/env python3
"""Check surface samples and probe one map page."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
BOX = (151.6, -27.8, 151.9, -27.3)


def check_fixture():
    with patch.object(cli, "SIZE", 2), patch.object(cli, "query", side_effect=[
            (cli.SOURCE_URL, {"count": 3}), (cli.SOURCE_URL, SAMPLE)]):
        data = cli.find(BOX, 1, False)
    first, second = data["results"]
    assert data["meta"]["next_page"] == 2 and second["site_id"] == 193
    assert first["observed"] == "1976-10-01" and first["carbon_value"] == 1.9
    assert first["carbon_unit"] == "%" and first["bottom_m"] == 0.1


if __name__ == "__main__":
    check_fixture()
    try:
        live = cli.find(BOX, 1, False)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert len(live["results"]) == cli.SIZE and live["meta"]["next_page"] == 2
        print("[PASS] fixture and live first page of", live["meta"]["total"], "observations")
