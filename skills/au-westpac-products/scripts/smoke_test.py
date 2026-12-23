#!/usr/bin/env python3
"""Check product reference fixtures and one current catalogue request."""
import json
from datetime import datetime, timezone
from pathlib import Path

import cli

TODAY = datetime(2026, 12, 23, tzinfo=timezone.utc)


def check_fixtures():
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    products, detail = [json.loads((fixtures / name).read_text(encoding="utf-8"))
                        for name in ("products.json", "life.json")]
    index = cli.parse_index(products, TODAY)
    assert set(index) == {"SavLife", "SavESaver"}
    item = cli.parse_detail(detail, index["SavLife"])
    assert item["fees"][0]["fixedAmount"]["amount"] == "0.00"
    assert item["eligibility"][0]["additionalValue"] == "18"
    assert item["depositRates"][1]["rate"] == "0.054"
    bonus = item["depositRates"][2]
    assert bonus["tiers"][0]["maximumValue"] == "150000.00"
    assert bonus["applicabilityConditions"] and bonus["additionalInfo"]
    assert item["lendingRates"][0]["rate"] == "0.1501"
    return products, detail


def main():
    check_fixtures()
    print("[PASS] fixture products, fees, rates and conditions")
    result = cli.lookup(["list"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(result["results"]) == result["meta"]["catalogue_total"] > 0
    assert all(r["brand"] == "Westpac" and r["lastUpdated"] for r in result["results"])
    print("[PASS] live complete product list and update times")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
