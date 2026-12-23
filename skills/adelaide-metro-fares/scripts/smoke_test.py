#!/usr/bin/env python3
"""Check Adelaide Metro prices, fee notes and a live fare table."""
import argparse
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/fares.html").read_text()


def fixtures():
    args = argparse.Namespace(group="regular", product="singletrip")
    result = cli.parse(SAMPLE, args, {})
    app, other = result["results"]
    assert app["peak"] == "$4.75" and app["fee_note"] is None
    assert other["off_peak"] == "$4.50" and "card fee" in other["fee_note"]
    assert result["meta"]["total"] == 23
    print("[PASS] fixture fares and fee note")


if __name__ == "__main__":
    fixtures()
    result = cli.run(["--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    meta = result["meta"]
    assert meta["total"] == len(result["results"]) + meta["skipped_count"] == 23
    assert result["results"] and meta["skipped_count"] == len(meta["skipped"])
    print("[PASS] live Adelaide fares", result["meta"]["page_modified"], result["meta"]["total"])
