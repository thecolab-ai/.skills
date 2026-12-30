#!/usr/bin/env python3
"""Check a live ranked search and its first record."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    args = ["--title", "Rabbit"]
    for step in range(2):
        data = cli.lookup(args)
        if data.get("error", {}).get("code") in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return
        assert data["results"], data.get("error")
        row = data["results"][0]
        if step:
            assert row["id"] == first["id"] and row["title"] == first["title"]
        else:
            first = row
            args = ["--id", str(first["id"])]
        print("[PASS] live", data["meta"]["returned"], "of", data["meta"]["total"], row["id"])


if __name__ == "__main__":
    main()
