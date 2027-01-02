#!/usr/bin/env python3
"""Fixture checks, then one live declaration and one live returns page."""
import cli
from test_contract import city, filings, regional


def live(label: str, argv: list[str], good) -> bool:
    data = cli.run([*argv, "--json"])
    if "error" in data:
        skipped = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", label, data["error"]["message"])
        return skipped
    passed = good(data)
    print("[PASS]" if passed else "[FAIL]", label, len(data["results"]), "results, dated", data["meta"].get("latest_data"))
    return passed


def main() -> int:
    regional()
    city()
    filings()
    print("[PASS] fixture declarations, city summaries and returns")
    declared = live("live 2025 regional declaration", ["results", "--election", "gw-2025"],
                    lambda d: len(d["results"]) == 8 and all(c.get("options") or any(p["status"] == "elected" for p in c["candidates"]) for c in d["results"]))
    filed = live("live 2025 city returns", ["returns", "--election", "pncc-2025"], lambda d: len(d["results"]) >= 30)
    return 0 if declared and filed else 1


if __name__ == "__main__":
    raise SystemExit(main())
