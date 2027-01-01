#!/usr/bin/env python3
"""Read the current Medsafe download and verify its register structure."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture lookup, missing region and extract age")
    out = cli.run(["--premises", "pharmacy", "--limit", "1"])
    if "error" in out:
        error = out["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    m = out["meta"]
    if m["rows_checked"]:
        assert m["rows_checked"] >= m["total"] >= m["returned"] == 1
    else:
        assert not out["results"] and "No pharmacies listed" in m["note"]
    print("[PASS] live", m["rows_checked"], "rows, register date", m["latest_data"],
          "over 31 days old", m["over_31_days"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
