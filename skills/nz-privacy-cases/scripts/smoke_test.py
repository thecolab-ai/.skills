#!/usr/bin/env python3
"""Probe the Privacy Commissioner's case notes index."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture dates, partial pages and excerpt search")
    out = cli.run(["notes"])
    if "error" in out:
        error = out["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    m = out["meta"]
    assert m["returned"] == len(out["results"]) == min(m["total"], cli.SIZE)
    print("[PASS] live notes", m["returned"], "of", m["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
