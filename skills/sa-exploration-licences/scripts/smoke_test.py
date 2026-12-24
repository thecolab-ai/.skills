#!/usr/bin/env python3
"""Read one mapped mineral exploration licence."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    data = cli.lookup(["--el", "7127"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return
    assert "error" not in data, data
    row, = data["results"]
    assert row["el"] == 7127 and row["geometry"]["type"] == "MultiPolygon"
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == 1
    print("[PASS] live", row["licence"], row["tenement_expiry_date"])


if __name__ == "__main__":
    main()
