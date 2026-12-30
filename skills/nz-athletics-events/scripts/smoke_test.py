#!/usr/bin/env python3
"""Check the calendar without accessing registration services."""
from datetime import datetime
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture calendar entries")
year = datetime.now(cli.NZ).year
doc = cli.lookup(["--from", f"{year}-01-01", "--to", f"{year}-12-31"])
if "error" in doc:
    if doc["error"]["code"] in (4, 5):
        print("[SKIP]", doc["error"]["message"])
        raise SystemExit(0)
    print("[FAIL]", doc["error"]["message"])
    raise SystemExit(1)
meta = doc["meta"]
assert meta["paging_complete"] and len(doc["results"]) == meta["total"] - meta["skipped_count"] > 0
print("[PASS] live calendar", meta["returned"], "of", meta["total"], "events", meta["pages"], "pages")
