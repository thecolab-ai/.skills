#!/usr/bin/env python3
"""Check one current Hamilton branch and directory."""
import cli


if __name__ == "__main__":
    d = cli.lookup(["--branch", "Central"])
    if "error" in d:
        print(d["error"])
        raise SystemExit(d["error"]["code"])
    m = d["meta"]
    assert m["total"] >= m["returned"] > 0 and not m["skipped"] and m["paging_complete"], m
    assert all(len(r["weekday_panel"]) == 7 for r in d["results"])
    print("PASS", m["total"], "locations", m["returned"], "Central", m["warnings"])
