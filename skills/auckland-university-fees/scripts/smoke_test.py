#!/usr/bin/env python3
"""Check estimates and one live programme."""
from pathlib import Path
import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/fees.html").read_text()


def fixture():
    annual, semester = cli.parse(BODY, "international")
    assert annual["estimate_high_nzd"] == "50000.00"
    assert semester["points"] == 60 and semester["services_fee_included"]


def main():
    fixture()
    print("[PASS] fixture")
    result = cli.run(["domestic", "--programme", "Nursing"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"] and all(row["estimate_low_nzd"] for row in result["results"])
    print("[PASS] Nursing listings", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
