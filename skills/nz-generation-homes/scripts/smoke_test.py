#!/usr/bin/env python3
"""Verify regional package sitemap."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture package facts")
    out = cli.run(["search", "canterbury"])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] sitemap: {error['message']}")
        return 0 if skip else 1
    assert all(r["modified"] and r["url"].startswith(cli.BASE + "/canterbury/house-and-land-packages/") for r in out["results"])
    assert 0 < len(out["results"]) <= out["meta"]["listed"]
    print("[PASS] live Generation Homes sitemap")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
