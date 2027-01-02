#!/usr/bin/env python3
"""Fixture checks, then all three live case layers."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture OIO, road stopping and tenure review cases")
    data = cli.run(["cases", "--limit", "1000", "--json"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5) and "HTTP 404" not in error["message"]
        print("[SKIP]" if skipped else "[FAIL]", "live access cases", error["message"])
        return 0 if skipped else 1
    kinds = {r["kind"] for r in data["results"]}
    if kinds != set(cli.KINDS) or not data["meta"].get("latest_data") or data["meta"]["skipped"]:
        print("[FAIL] live access cases: kinds", sorted(kinds), "skipped", data["meta"]["skipped"])
        return 1
    print("[PASS] live access cases,", data["meta"]["matched"], "read, snapshot", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
