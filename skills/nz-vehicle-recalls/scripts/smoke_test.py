#!/usr/bin/env python3
"""Check a trimmed synthetic feed then one live history response."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/notices.json").read_text())


def run(*argv, raw=SAMPLE, error=None, now=datetime(2026, 12, 23)):
    with patch.object(cli, "MIN_ROWS", 3), patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_json", return_value=raw, side_effect=error):
        clock.now.return_value = now
        return cli.read(argv)


def fixtures():
    data = run("--campaign", "a01")
    assert data["meta"]["latest_data"] == "2026-12-01"
    new, old = data["results"]
    assert new["Statement"] is None and new["Years"] is None
    assert old["Status"] == "85 Percent Complete" and old["Models"] == "One, Two"


def main():
    fixtures()
    print("[PASS] fixture duplicate campaign numbers and nullable fields")
    result = cli.read(["--make", "Nissan", "--include-complete"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert result["meta"]["paging_complete"] and result["results"]
    assert all(r["Make"].casefold() == "nissan" for r in result["results"])
    print("[PASS] live NZTA recalls", result["meta"]["feed_rows"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
