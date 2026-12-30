#!/usr/bin/env python3
"""Read one complete historical report."""
import cli


def main():
    data = cli.lookup(["--year", "2025"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["meta"]["latest_data"] == "2025-12-31"
    assert not data["meta"]["partial"] and len(data["results"]) == 28
    assert all(len(r["products_litres_pac"]) == 9 for r in data["results"])
    print("[PASS] 28 regional quarters and nine product types")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
