#!/usr/bin/env python3
"""Check a trimmed workbook offline and one live WA Schools List."""
import cli
from test_contract import check_list


def main():
    check_list()
    print("[PASS] fixture school codes, address filters, census semester, workbook and network failures")
    data = cli.run(["--postcode", "6725", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] " + error["message"])
            return 0
        print("[FAIL] " + error["message"])
        return error["code"]
    meta = data["meta"]
    assert meta["directory_total"] >= meta["matches"] == len(data["results"]) > 0
    assert all(r["postcode"] == "6725" for r in data["results"])
    print(f'[PASS] live {meta["matches"]} postcode matches in {meta["directory_total"]} records, {meta["census_period"]}')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
