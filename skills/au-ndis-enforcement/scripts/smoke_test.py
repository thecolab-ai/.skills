#!/usr/bin/env python3
"""Check one Commission search without logging names or details."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    data = cli.run(["--name", "care", "--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", "live", error["message"])
        return 0 if skip else 1
    if not data["results"]:
        assert data["meta"]["total"] == 0 and "None listed" in data["meta"]["warning"]
    assert all("care" in r["published_name"].casefold() for r in data["results"])
    print("[PASS] live enforcement search", len(data["results"]), "headings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
