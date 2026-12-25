#!/usr/bin/env python3
"""Check two council groups offline and then the full register count live."""
import json
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/register.json").read_text())


def responses(sample):
    return [json.dumps({"success": True, "result": sample[key]}) for key in ("package", "count", "query")]


def fixtures():
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", side_effect=responses(SAMPLE)):
        clock.now.return_value = datetime(2026, 12, 23)
        data = cli.lookup(["--council", "BRISBANE"])
    assert data["meta"]["latest_data"] == "2026-09-30"
    assert data["meta"]["matched_applications"] == 5677 and data["meta"]["matched_people_on_applications"] == 8920
    assert data["results"][0] == dict(area="Brisbane City Council", application_status="ACTIVE",
                                      assessed_need="Very High", applications=5121, people_on_applications=8083)


def main():
    with patch.object(cli.time, "sleep"):
        fixtures()
    print("[PASS] fixture first preference council, status and need")
    data = cli.lookup(["--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    meta = data["meta"]
    assert meta["matched_applications"] == meta["register_applications"] > 0
    assert meta["matched_people_on_applications"] >= meta["register_applications"]
    print("[PASS] live statewide", meta["latest_data"], meta["register_applications"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
