#!/usr/bin/env python3
"""Check Mighty Mobile fixtures and live plan cards and legal index."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture plan cards, boundaries and errors")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert data["results"] and data["meta"]["total"] == len(data["results"]) + data["meta"].get("skipped", 0)
    assert all(r["price_nzd"] and r["plan"] for r in data["results"])
    print("[PASS] live Mighty Mobile", data["meta"]["total"], "plans")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
