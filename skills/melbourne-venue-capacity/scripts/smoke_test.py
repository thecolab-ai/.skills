#!/usr/bin/env python3
"""Check a bounded annual export live."""
import cli

if __name__ == "__main__":
    d = cli.lookup(["patrons", "2025"])
    if "error" in d:
        raise SystemExit(d["error"]["message"])
    meta = d["meta"]
    assert meta["returned"] == len(d["results"]) > 0
    assert meta["total"] == meta["returned"] + meta["skipped"]
    print("[PASS] 2025 patron rows", meta["returned"], "skipped", meta["skipped"])
