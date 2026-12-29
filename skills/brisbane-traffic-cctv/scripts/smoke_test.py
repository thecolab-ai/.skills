#!/usr/bin/env python3
"""Offline parser check plus one live register lookup."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture register, filters and coordinates")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["search", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] network error", data["error"])
        return 0
    if code:
        print("[FAIL]", data["error"])
        return 1
    meta = data["meta"]
    assert len(data["results"]) == meta["matched"] == meta["total"] - meta["skipped_count"] > 0
    assert meta["latest_data"] and meta["retrieved_at"].endswith("Z")
    print("[PASS] live council register", meta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
