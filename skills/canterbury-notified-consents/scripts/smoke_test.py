#!/usr/bin/env python3
"""Check offline and live ECan index structure."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture four stages, explicit empty notice, malformed sections and filters")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    assert len(data["results"]) == 4 and data["meta"]["total"] > 0
    assert all(g["notice"] or g["applications"] for g in data["results"])
    print("[PASS] live index applications", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
