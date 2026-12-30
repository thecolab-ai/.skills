#!/usr/bin/env python3
"""Verify the current first buy NSW page."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    data = cli.run(["--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", "live", error["message"])
        return 0 if skip else 1
    meta = data["meta"]
    assert len(data["results"]) + meta["skipped_count"] == min(meta["total"], 10)
    assert all(r["url"].startswith(cli.ROOT + "/") for r in data["results"])
    print("[PASS] live", meta["returned"], "of", meta["total"], "opportunities")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
