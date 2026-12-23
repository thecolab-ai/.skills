#!/usr/bin/env python3
"""Check a live map extract."""
from contextlib import redirect_stdout
import io
import json

import cli

if __name__ == "__main__":
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--bbox", "176.34,-38.18,176.35,-38.17", "--format", "geojson"])
    data = json.loads(out.getvalue())
    if code:
        print(data["error"])
        raise SystemExit(code)
    meta = data["meta"]
    assert meta["paging_complete"] and 0 < len(data["features"]) == meta["returned"] <= meta["total"]
    for f in data["features"]:
        x, y = f["geometry"]["coordinates"]
        assert 176.34 <= x <= 176.35 and -38.18 <= y <= -38.17
    print("[PASS]", meta["total"], "mapped points,", meta["returned"], "in box,", meta["latest_data"])
