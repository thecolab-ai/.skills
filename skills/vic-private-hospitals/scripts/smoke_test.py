#!/usr/bin/env python3
"""Read one contact workbook without printing facility details."""
import cli

if __name__ == "__main__":
    data = cli.lookup(["hospitals"])
    if "error" in data:
        raise SystemExit(data["error"]["message"])
    assert data["meta"]["total"] == len(data["results"]) > 0
    print("[PASS] live hospitals", data["meta"]["total"], data["meta"]["latest_data"])
