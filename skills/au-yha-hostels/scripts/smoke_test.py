#!/usr/bin/env python3
"""Check listing and arrival details for one Queensland property."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] offline cards and arrival information")
    data = cli.lookup(["--state", "QLD", "--hostel", "coolangatta-kirra-beach"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return
    assert "error" not in data, data
    r, = data["results"]
    assert r["check_in"] and r["reception"] and r["facilities"]
    print("[PASS] live", r["name"], r["check_out"])


if __name__ == "__main__":
    main()
