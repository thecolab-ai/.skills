#!/usr/bin/env python3
"""Check a search and the payment date on a linked entry."""
import cli
from test_contract import fixtures, NAME


def main():
    fixtures()
    args = ["--query", NAME]
    for step in ("search", "entry"):
        data = cli.run([*args, "--json"])
        if "error" in data:
            error = data["error"]
            skip = error["code"] in (4, 5)
            print("[SKIP]" if skip else "[FAIL]", "live", step, error["message"])
            return 0 if skip else 1
        row = data["results"][0]
        if step == "search":
            args = ["--entry", row["entry"]]
            expected = row["date_paid"]
        else:
            assert row["date_paid"] == expected and row["infringement_number"]
        print("[PASS] live", step, data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
