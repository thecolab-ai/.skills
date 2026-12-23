#!/usr/bin/env python3
"""Check the repayment bands offline and with a single IRD request."""
from test_contract import check_fixture
from cli import lookup


def main():
    check_fixture()
    print("[PASS] fixture repayment bands, conditions, and errors")
    data = lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert len(data["results"]) == data["meta"]["total"] == 6
    assert all(r["by_30_september"] and r["total_by_31_march"] for r in data["results"])
    print("[PASS] live IRD repayment bands", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
