#!/usr/bin/env python3
"""Verify the program sitemap and one matching grant summary."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    for args in (["--keywords", "energy", "--limit", "2"], ["--program", "energy-savings-scheme-nsw"]):
        result = cli.run(args)
        if "error" in result:
            error = result["error"]
            if error["code"] in (4, 5):
                print("[SKIP] live", error["message"])
                return 0
            print("[FAIL] live", error)
            return 1
        rows = result["results"]
        if args[0] == "--keywords":
            assert rows and all("energy" in row["program"].split("-") for row in rows)
        else:
            assert len(rows) == 1 and rows[0]["published_status"] and rows[0]["audience"]
        print("[PASS] live", args[0], result["meta"]["total"], result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
