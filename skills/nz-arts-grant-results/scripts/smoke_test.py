#!/usr/bin/env python3
"""Read a historical published funding round."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] sitemap and funding figures")
    out = cli.run(["--round", "annual-arts-grants-2021-22"])
    if "error" in out:
        error = out["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    row, = out["results"]
    assert row["results_posted"] == out["meta"]["latest_data"]
    print("[PASS] live", row["title"], row["results_posted"], row["grants_awarded"], row["funding_awarded"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
