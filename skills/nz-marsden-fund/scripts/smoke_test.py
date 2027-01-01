#!/usr/bin/env python3
"""Probe the 2026 Marsden Fund round."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] project grouping, affiliations and award amounts")
    out = cli.run(["2026", "--project", "26-AUT-001"])
    if "error" in out:
        error = out["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    row, = out["results"]
    assert row["project_id"] == "26-AUT-001" and row["funding_nzd_ex_gst"] > 0
    print("[PASS] live awards", out["meta"]["total"], row["project_id"], row["funding_nzd_ex_gst"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
