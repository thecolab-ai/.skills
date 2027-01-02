#!/usr/bin/env python3
"""Fixture checks, then one live date with a known answer."""
from offline import live
from test_contract import check


def main() -> int:
    check()
    print("[PASS] fixture periods, dates, names, gaps and errors")
    data = live("on", "whakaari", "2019-12-09")
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live alert history:", data["error"]["message"])
        return 0
    assert "error" not in data, data
    if data["meta"].get("unavailable"):
        print("[SKIP]", data["meta"]["notes"][0])
        return 0
    assert 4 in [r.get("level") for r in data["results"]], data
    print("[PASS] live Whakaari record includes level 4 on 2019-12-09, newest change", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
