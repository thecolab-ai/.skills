#!/usr/bin/env python3
"""Check host rates offline and on each IRD page."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture host rates, conditions and errors")
    for kind in cli.URLS:
        data = cli.lookup([kind])
        if data.get("error", {}).get("code") in (4, 5):
            print("[SKIP]", data["error"]["message"])
            return 0
        assert "error" not in data, data
        assert data["results"] and data["meta"]["total"] == len(data["results"])
        assert data["meta"]["conditions"]
        print("[PASS] live", kind, data["results"][0]["income_year"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
