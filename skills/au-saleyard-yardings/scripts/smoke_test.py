#!/usr/bin/env python3
"""Check a recorded zero and a historical reporting period."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


if __name__ == "__main__":
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[SAMPLE["directory"], SAMPLE["report"]]):
        row, = cli.lookup(["sheep", "--saleyard", "POW"], date(2026, 12, 24))["results"]
        assert row["head_count"] == 0 and row["sale_type"] == "Store"
    print("[PASS] fixture Powranna zero")
    doc = cli.lookup(["Cattle", "--end", "2026-12-16"])
    if "error" in doc:
        skip = doc["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", doc["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert not doc["meta"]["partial"] and doc["results"]
    print("[PASS] live", doc["meta"]["latest_data"], doc["meta"]["total"], "source rows")
