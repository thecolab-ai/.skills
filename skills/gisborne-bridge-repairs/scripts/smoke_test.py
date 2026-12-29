#!/usr/bin/env python3
"""Check a named site fixture and a live map extract."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def fixture():
    page = json.loads((Path(__file__).parents[1] / "tests/fixtures/map.json").read_text())
    index = {"objectIdFieldName": "objectid", "objectIds": [514, 535, 565]}
    with patch.object(cli, "fetch_json", side_effect=[index, page]), redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--site", "Māta–Huiarua", "--category", "Destroyed Bridges", "--json"])
    assert code == 0
    row, = json.loads(out.getvalue())["results"]
    assert row["id"] == 565 and row["estimated_completion_quarter"] == "Apr-Jun 2027"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture site, category and quarter")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--bbox", "177.6,-38.55,177.62,-38.53", "--format", "geojson"])
    data = json.loads(out.getvalue())
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live network error:", data["error"]["message"])
        raise SystemExit(0)
    if code:
        print(data["error"])
        raise SystemExit(code)
    meta = data["meta"]
    assert meta["paging_complete"] and 0 < len(data["features"]) == meta["returned"] <= meta["total"]
    for f in data["features"]:
        x, y = f["geometry"]["coordinates"]
        assert 177.6 <= x <= 177.62 and -38.55 <= y <= -38.53
    print("[PASS] live", meta["total"], "mapped projects,", meta["returned"], "in box,", meta["latest_data"])
