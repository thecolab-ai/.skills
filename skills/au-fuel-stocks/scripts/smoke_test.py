#!/usr/bin/env python3
"""Probe the latest national product stock figures."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return
    assert "error" not in data, data
    rows = data["results"]
    assert {row["product"] for row in rows} == set(cli.PRODUCTS)
    assert {row["month"] for row in rows} == {data["meta"]["latest_data"]}
    assert any(row["consumption_cover_days"] is not None and row["stock_ml"] is not None for row in rows)
    print("[PASS] live national fuel stocks", rows[0]["month"], len(rows))


if __name__ == "__main__":
    main()
