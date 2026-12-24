#!/usr/bin/env python3
"""Check the fixture and both trans-Tasman rankings live."""
from datetime import datetime, timezone
import json
from pathlib import Path

import cli

if __name__ == "__main__":
    page = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["html"]
    _, rows, skipped = cli.parse(page, datetime(2026, 8, 3, tzinfo=timezone.utc))
    assert len(rows) == 3 and not skipped
    print("[PASS] fixture")
    data = cli.lookup([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert not data["meta"]["partial"] and len(data["results"]) == 2
    print("[PASS] live", data["meta"]["total"], "ranked rows")
