#!/usr/bin/env python3
"""Check a past July to June list with a published banking entry."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    data = cli.run(["--year", "2025", "--name", "Westpac", "--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", "live", error["message"])
        return 0 if skip else 1
    assert any(r["undertaking_month"] == "2025-11" and r["documents"] for r in data["results"])
    print("[PASS] live 2025 to 2026 undertaking and document links")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
