#!/usr/bin/env python3
"""Check a coastal boundary live after exercising offline fixtures."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture beach sections and failures")
    data = cli.lookup(["whangarei", "Tip Road"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    sections = {row["section"] for row in data["results"]}
    assert sections == {"Year-round off-leash beaches", "Coastal dog bans"}
    print("[PASS] live Tip Road", data["meta"]["latest_data"], data["meta"]["returned"], "sections")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
