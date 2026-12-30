#!/usr/bin/env python3
"""Read NSW mine safety alerts from a known publication year."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    data = cli.lookup(["--year", "2026"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return
    assert "error" not in data, data
    rows, m = data["results"], data["meta"]
    assert len(rows) + m["skipped_count"] == m["total"] and m["paging_complete"]
    assert rows and all(r["published"].startswith("2026-") and r["document_type"] == "Safety alert" for r in rows)
    print("[PASS] live", len(rows), "alerts", m["latest_data"])


if __name__ == "__main__":
    main()
