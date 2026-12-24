#!/usr/bin/env python3
"""Check the fixture and one complete export."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture option definitions, restrictions, missing notes and errors")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert len(data["results"]) == data["meta"]["total"] > 0
    assert any(r["published_note"] and len(r["options"]) > 1 for r in data["results"])
    print("[PASS] live complete council export", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
