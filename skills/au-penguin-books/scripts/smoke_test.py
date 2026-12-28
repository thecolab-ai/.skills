#!/usr/bin/env python3
"""Check the Australian publisher's book page and exact ISBN."""
from test_contract import cli, fixtures


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: edition details and alternate ISBN")
    isbn = "9781784878979"
    result = cli.query([isbn])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            raise SystemExit(0)
        raise SystemExit("[FAIL] live: " + error["message"])
    row, = result["results"]
    assert row["isbn"] == isbn and row["published"] and row["title"]
    print("[PASS] live: Penguin Books Australia", row["published"])
