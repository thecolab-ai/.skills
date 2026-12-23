#!/usr/bin/env python3
"""Check the first current GrantConnect page after testing fixtures."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    result = cli.run(["--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    total = result["meta"]["total"]
    assert len(result["results"]) == min(cli.SIZE, total) > 0
    assert all(r["opportunity_url"].startswith(cli.ROOT + "/Go/Show?") for r in result["results"])
    print("[PASS] live GrantConnect opportunities with detail links, total", total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
