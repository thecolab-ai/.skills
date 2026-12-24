#!/usr/bin/env python3
"""Check both fixtures and one complete export with service notices."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture fares, cross-references, holiday notices and errors")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data and not data["meta"]["partial"], data["meta"]
    assert len(data["results"]) == data["meta"]["total"] and data["meta"]["notices"]
    assert any(r["one_way_aud"] is not None for r in data["results"])
    print("[PASS] live Council Cabs entries", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
