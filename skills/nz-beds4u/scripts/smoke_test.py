#!/usr/bin/env python3
"""Check listing and option prices independently before a bounded live probe."""
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def check_fixture():
    (model,), skipped = cli.suggestions(SAMPLE["suggest"])
    assert not skipped
    rows, stamp, skipped = cli.variants(SAMPLE["ajax"], SAMPLE["product"], model["handle"])
    assert stamp.endswith("+13:00") and len(rows) == 2
    assert rows[0]["price_nzd"] == "300.05" and not rows[0]["available"]
    assert rows[1]["available"] and rows[1]["options"]["Size"] == "King Single" and not skipped


def main():
    check_fixture()
    print("[PASS] fixture option prices and availability")
    args = ["suggest", "mattress"]
    for _ in range(2):
        data = cli.lookup(args)
        if "error" in data:
            skip = data["error"]["code"] in (4, 5)
            print("[SKIP]" if skip else "[FAIL]", args[0], data["error"]["message"])
            return 0 if skip else 1
        rows = data["results"]
        assert rows and data["meta"]["returned"] == len(rows)
        print("[PASS] live", args[0], len(rows))
        if args[0] == "suggest":
            assert not data["meta"]["paging_complete"]
            args = ["variants", rows[0]["handle"]]
        else:
            assert all(row["price_nzd"] and row["options"] for row in rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
