#!/usr/bin/env python3
"""Fixture checks, then the live page and the text of its first direction."""
import cli
from test_contract import listing, reading


def live(label: str, argv: list[str], good) -> dict | None:
    data = cli.run([*argv, "--json"])
    if "error" in data:
        skipped = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", label, data["error"]["message"])
        return {} if skipped else None
    print("[PASS]" if good(data) else "[FAIL]", label, len(data["results"]), "found, page updated", data["meta"]["page_updated"])
    return data if good(data) else None


def main() -> int:
    listing()
    reading()
    print("[PASS] fixture page, library and PDF text")
    page = live("live directions page", ["list"], lambda d: all(r["file_url"] for r in d["results"]))
    first = next((r["direction"] for r in (page or {}).get("results", []) if r["direction"]), None)
    if first and live(f"live text of {first}", ["read", first], lambda d: len(d["results"][0]["text"]) > 300) is None:
        return 1
    return 1 if page is None else 0


if __name__ == "__main__":
    raise SystemExit(main())
