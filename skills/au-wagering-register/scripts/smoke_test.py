#!/usr/bin/env python3
"""Live ACMA website host lookup."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    host = "www.tab.com.au"
    data = cli.run(["--host", host, "--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", "live", error["message"])
        return 0 if skip else 1
    meta = data["meta"]
    assert meta["register_rows"] >= meta["total"] >= meta["returned"] > 0
    assert all(r["host"] == host and r["licensing_authority"] for r in data["results"])
    print("[PASS] live ACMA", meta["register_rows"], "entries", meta["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
