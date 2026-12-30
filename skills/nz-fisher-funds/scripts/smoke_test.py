#!/usr/bin/env python3
"""Check Fisher Funds fixtures and one live table."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture fund tables, boundaries and errors")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    meta = data["meta"]
    assert data["results"] and meta["total"] == len(data["results"]) + meta["skipped_count"]
    if meta["skipped"]:
        print("[WARN] skipped", meta["skipped"])
    assert all(r["scheme"] and r["name"] for r in data["results"])
    print("[PASS] live Fisher Funds", data["meta"]["total"], data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
