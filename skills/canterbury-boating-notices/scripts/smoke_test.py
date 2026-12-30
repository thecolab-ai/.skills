#!/usr/bin/env python3
"""Check offline and live ECan boating listings."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture events, hazards, document links, malformed sections and filters")
    data = cli.lookup(["events"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    assert len(data["results"]) > 0 and data["meta"]["paging_complete"]
    assert {r["section"] for r in data["results"]} == set(cli.SECTIONS["events"])
    print("[PASS] live event and document listings", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
