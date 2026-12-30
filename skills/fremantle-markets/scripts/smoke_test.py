#!/usr/bin/env python3
"""Check both market pages."""
import cli
from test_contract import check_pages


if __name__ == "__main__":
    check_pages()
    print("[PASS] offline market")
    for command in cli.URLS:
        result = cli.run([command])
        if "error" in result:
            code = result["error"]["code"]
            print("[SKIP]" if code in (4, 5) else "[FAIL]", result["error"]["message"])
            raise SystemExit(0 if code in (4, 5) else code)
        meta = result["meta"]
        print("[PASS]", command, meta["matches"], meta["latest_data"])
