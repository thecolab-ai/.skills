#!/usr/bin/env python3
"""Read the smaller team archive after exercising both fixture archives."""
import cli
from test_contract import fixtures

if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture results, margins, ties and paging")
    data = cli.lookup(["women"])
    code = data.get("error", {}).get("code", 0)
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    else:
        assert not code, data.get("error")
        m = data["meta"]
        assert m["returned"] > 0 and m["total"] + m["skipped_count"] == m["indexed"]
        assert all("Australia" in r["teams"] and r["outcome"] for r in data["results"])
        print("[PASS] live", m["indexed"], "matches through", m["latest_data"])
