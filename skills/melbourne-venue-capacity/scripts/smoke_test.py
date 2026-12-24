#!/usr/bin/env python3
"""Check a bounded annual export live."""
import cli

if __name__ == "__main__":
    d = cli.lookup(["patrons", "2025"])
    if "error" in d:
        if d["error"]["code"] not in (4, 5):
            raise SystemExit(d["error"]["message"])
        print("[SKIP] live", d["error"]["message"])
        raise SystemExit(0)
    meta = d["meta"]
    assert meta["returned"] == len(d["results"]) > 0
    assert meta["total"] == meta["returned"] + meta["skipped"]
    print("[PASS] live 2025 patron rows", meta["returned"], "skipped", meta["skipped"])
