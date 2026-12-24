#!/usr/bin/env python3
"""Check all ten NT taxi tables live."""
import cli


def main():
    data = cli.lookup([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    meta = data["meta"]
    assert not meta["partial"], meta["issues"]
    assert meta["returned"] == 50 and meta["conditions"]["fees_and_exemptions"]
    print("[PASS]", meta["returned"], "rows, rates as of", meta["rates_as_of"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
