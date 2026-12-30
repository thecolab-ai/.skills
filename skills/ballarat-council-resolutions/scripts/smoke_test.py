#!/usr/bin/env python3
"""Check sample decisions and a historical meeting in the register."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
INFO = {"dataset_id": "council-resolutions",
        "metas": {"default": {"modified": "2026-11-12T17:45:13+00:00", "records_count": len(SAMPLE)}}}


def fixture(*args, rows=SAMPLE, info=INFO):
    with patch.object(cli, "get", side_effect=[info, rows]):
        return cli.read(args)


def check_fixture():
    data = fixture("--number", "r107/16")
    assert data["results"] == [SAMPLE[1]]
    assert data["meta"]["partial"] and data["meta"]["incomplete_records"] == 1
    assert fixture("--search", "the removal")["results"] == [SAMPLE[1]]
    assert fixture("--meeting", "2026-10-14")["results"] == [SAMPLE[0]]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture labels, dates, missing details and line breaks")
    result = cli.read(["--meeting", "2026-10-14"])
    if "error" in result:
        if result["error"]["code"] in (4, 5):
            print("[SKIP] network error", result["error"])
        else:
            raise SystemExit(result["error"])
    else:
        meta = result["meta"]
        assert meta["paging_complete"] and meta["matched"] >= 1
        assert SAMPLE[0] in result["results"]
        print("[PASS] live meeting", meta["matched"], "matches from", meta["total"], "source rows")
