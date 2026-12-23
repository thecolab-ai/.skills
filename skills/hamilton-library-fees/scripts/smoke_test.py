#!/usr/bin/env python3
"""Check both parts of the live library schedule."""
import cli


if __name__ == "__main__":
    data = cli.lookup([])
    if "error" in data:
        print(data["error"])
        raise SystemExit(data["error"]["code"])
    m = data["meta"]
    assert m["total"] == m["returned"] > 0 and not m["skipped"] and m["paging_complete"], m
    assert set((*cli.LOANS, cli.OTHER, cli.ROOMS, cli.MEMBER)) <= {r["group"] for r in data["results"]}
    print("PASS", m["total"], "library fees from", m["valid_from"])
