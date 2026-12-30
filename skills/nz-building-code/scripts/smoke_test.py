#!/usr/bin/env python3
"""Check offline scope and live documents."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture clauses and versions")
    out = cli.run(["documents", "G4"])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] documents: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["total"] >= len(out["results"]) > 0
    assert all(r["pdf_url"] and r["title"] and r["effective_on"] for r in out["results"])
    print("[PASS] live MBIE ventilation documents")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
