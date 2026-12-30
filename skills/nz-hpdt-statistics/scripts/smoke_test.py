#!/usr/bin/env python3
"""Check offline fixtures and the live HPDT table."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture totals, exclusions and published blanks")
    out = cli.run(["--profession", "Nurses"])
    if "error" in out:
        error = out["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    assert all(r["profession"] == "Nurses" and r["year"] for r in out["results"])
    print("[PASS] live HPDT", out["meta"]["total"], "rows,", len(out["results"]), "dated Nurses rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
