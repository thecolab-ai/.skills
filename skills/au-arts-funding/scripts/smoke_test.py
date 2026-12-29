#!/usr/bin/env python3
"""Check the fixture and all open listings."""
import cli
from test_contract import check_fixture

if __name__ == "__main__":
    check_fixture()
    result = cli.lookup([])
    if "error" in result:
        raise SystemExit(result["error"]["message"])
    rows = result["results"]
    assert len(rows) + result["meta"]["skipped_count"] == result["meta"]["total"]
    assert rows or "No opportunities listed" in result["meta"]["notice"]
    assert all(r["availability"] == "Open" for r in rows)
    print("[PASS]", len(rows), "open listings,", len(result["meta"]["source_pages"]), "pages")
