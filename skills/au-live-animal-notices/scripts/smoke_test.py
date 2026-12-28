#!/usr/bin/env python3
"""Check the three advisory index tables."""
from test_contract import cli, fixture_checks

if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture dates, notice numbers and skipped rows")
    out = cli.lookup(["--json"])
    if out.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", out["error"]["message"])
    else:
        assert "error" not in out, out.get("error")
        meta = out["meta"]
        assert meta["total"] == meta["returned"] + meta["skipped_count"] and meta["paging_complete"]
        assert out["results"] and all(bool(r["published"]) == (r["section"] == cli.SECTIONS[0])
                                      for r in out["results"])
        print("[PASS] live", meta["returned"], "of", meta["total"], "notices", meta["latest_data"])
