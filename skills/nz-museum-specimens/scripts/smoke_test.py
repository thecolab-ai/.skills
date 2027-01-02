#!/usr/bin/env python3
"""Fixture checks, then one live species at both museums."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture catalogue numbers, dates and citations")
    data = cli.run(["search", "Eleusine indica", "--limit", "2"])
    if "error" in data:
        skipped = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live specimens:", data["error"]["message"])
        return 0 if skipped else 1
    if not data["results"]:
        print("[FAIL] live specimens: none came back for a species both museums hold")
        return 1
    print("[PASS] live specimens:", ", ".join(f"{m['museum']} {m['matching']}" for m in data["meta"]["museums"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
