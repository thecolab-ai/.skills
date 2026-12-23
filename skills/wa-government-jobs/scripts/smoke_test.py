#!/usr/bin/env python3
"""Check listing fixtures and one live WA job search page."""
import cli
from test_contract import check_pages


def main():
    check_pages()
    print("[PASS] fixture totals, paging, deadlines and errors")
    result = cli.run(["perth", "--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] " + error["message"])
            return 0
        print("[FAIL] " + error["message"])
        return error["code"]
    meta = result["meta"]
    assert meta["total"] >= meta["returned"] == len(result["results"]) > 0
    assert all(r["listed_closing_awst"].endswith("+08:00") for r in result["results"])
    print(f'[PASS] live Perth keyword {meta["returned"]} of {meta["total"]}')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
