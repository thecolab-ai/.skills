#!/usr/bin/env python3
"""Read one live page after offline checks."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture determinations, missing summaries, pagination and errors")
    out = cli.run(["search"])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] search: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["reported_total"] >= len(out["results"]) == 10
    assert out["meta"]["next_page"] == 2
    assert all(r["issued"] and r["pdf_url"].endswith(".pdf") for r in out["results"])
    print("[PASS] live decision dates, PDF links and register paging")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
