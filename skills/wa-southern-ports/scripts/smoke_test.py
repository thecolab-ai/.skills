#!/usr/bin/env python3
"""Compare the public schedule and feed."""
import cli
from test_contract import check_schedule


if __name__ == "__main__":
    check_schedule()
    print("[PASS] fixture offline schedule")
    result = cli.run([])
    if "error" in result:
        code = result["error"]["code"]
        print("[SKIP]" if code in (4, 5) else "[FAIL]", result["error"]["message"])
        raise SystemExit(0 if code in (4, 5) else code)
    meta = result["meta"]
    print("[PASS] live", meta["published_calls"], "port calls, latest departed ETD", meta["latest_departed_etd"])
