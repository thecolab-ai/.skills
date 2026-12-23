#!/usr/bin/env python3
"""Snowy Hydro report and one live request."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture timestamps, dated depths, missing data and site selection")
    data = cli.lookup(["--year", "2026"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    rows = data["results"]
    assert len(rows) == data["meta"]["year_observations"] > 0
    assert any(r["depth_cm"] is not None for r in rows)
    print(f"[PASS] {len(rows)} live archive readings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
