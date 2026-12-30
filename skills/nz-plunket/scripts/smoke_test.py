#!/usr/bin/env python3
"""Check directory records and the regional search."""
import json
from pathlib import Path
import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/region.json").read_text()


def fixture():
    clinic, group = cli.listings(json.loads(SAMPLE), "example-west")
    assert clinic["directory_hours"] is None and clinic["address"] == group["address"]
    assert group["directory_hours"] == "Tuesday in term only" and group["url"].endswith("/group/")


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.run(["--region", "Southland"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert len(data["results"]) == data["meta"]["total"]
    print("[PASS] live Southland listings", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
