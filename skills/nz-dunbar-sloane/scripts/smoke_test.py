#!/usr/bin/env python3
"""Check one small public catalogue query."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture sale, lot prices and paging")
    data = cli.lookup(["--sale", "1979", "--query", "topaz"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return
    assert "error" not in data, data
    m = data["meta"]
    assert m["returned"] + m["skipped_count"] == m["page_entries"]
    assert data["results"] and all(r["url"].startswith(cli.BASE + "/1979/catalogue/") for r in data["results"])
    print("[PASS] live catalogue", m["returned"], "lots")


if __name__ == "__main__":
    main()
