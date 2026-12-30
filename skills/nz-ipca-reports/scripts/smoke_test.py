#!/usr/bin/env python3
"""Check one complete past year's first investigation index page."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] report and summary labels, dates, partial last page")
    out = cli.run(["2025"])
    if "error" in out:
        error = out["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    m = out["meta"]
    assert m["returned"] == len(out["results"]) == cli.SIZE
    print("[PASS] live 2025 IPCA reports", m["returned"], "on page 1 of", m["pages"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
