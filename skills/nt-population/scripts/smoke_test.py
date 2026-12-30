#!/usr/bin/env python3
"""Read the latest health district estimates and check coverage."""
import cli


def main():
    data = cli.lookup(["districts", "--year", str(cli.END)])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"] and not data["meta"]["partial"]
    assert all(r["cells_summed"] == 72 for r in data["results"])
    print("[PASS]", len(data["results"]), "health districts with complete population estimates")


if __name__ == "__main__":
    raise SystemExit(main())
