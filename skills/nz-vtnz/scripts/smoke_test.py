#!/usr/bin/env python3
"""Check alerts and service availability fields offline and read one directory live."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/directory.json").read_text())
NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def fixtures():
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_json", return_value=SAMPLE):
        clock.now.return_value = NOW
        data = cli.read(["--region", "sample"])
    assert data["meta"]["unlisted_services_count"] == 1
    first, old = data["results"]
    assert first["alerts"] == ["Notice See conditions"] and first["services"] == ["Example service"]
    assert old["older_than_year"] and old["services"] is None and old["alerts"] == ["Notice Closed"]


def main():
    fixtures()
    print("[PASS] fixture service and branch alerts")
    result = cli.read(["--service", "Driver Licensing"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert result["meta"]["paging_complete"] and result["results"]
    assert all("Driver Licensing" in r["services"] for r in result["results"])
    print("[PASS] live VTNZ driver licensing", result["meta"]["returned"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
