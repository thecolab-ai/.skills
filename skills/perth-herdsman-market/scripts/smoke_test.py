#!/usr/bin/env python3
"""One small live keyword lookup."""
import cli
from test_contract import check_store

if __name__ == "__main__":
    check_store()
    print("[PASS] fixture offline checks")
    data = cli.run(["--search", "platter"])
    if "error" in data:
        code = data["error"]["code"]
        print("[SKIP]" if code in (4, 5) else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if code in (4, 5) else code)
    print("[PASS] live", len(data["results"]), "online platter search results")
