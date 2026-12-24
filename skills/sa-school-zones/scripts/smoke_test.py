#!/usr/bin/env python3
"""Exercise a shared Adelaide zone offline and live."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
ARGS = "--year 2027 --level 7 --lat -34.9285 --lon 138.6007".split()
LAYER = {"name": "HighSchoolZones2027EY7", "id": 10, "geometryType": "esriGeometryPolygon"}


def fixture(args=ARGS, data=DATA, count=2, layers=(LAYER,), year=2026):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli.nzfetch, "fetch_json", side_effect=[{"layers": list(layers)}, {"count": count}, data]) as mock:
        clock.now.return_value = datetime(year, 12, 23)
        output = cli.lookup(args)
        if mock.call_count == 3:
            url = mock.call_args.args[0]
            assert "/10/query?" in url and "geometry=138.6007%2C-34.9285" in url
            assert "is_visible_fas%3D1" in url and "esriSpatialRelIntersects" in url
        return output


def check():
    data = fixture()
    assert data["meta"]["latest_data"] == "2027" and not data["meta"]["partial"]
    assert data["meta"]["total"] == 2 and data["meta"]["paging_complete"]
    assert [(r["org_num"], r["name"]) for r in data["results"]] == [
        (768, "Adelaide High School"), (1919, "Adelaide Botanic High School")]


if __name__ == "__main__":
    check()
    print("[PASS] shared zone fixture")
    data = cli.lookup(ARGS)
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
        else:
            raise SystemExit(error["message"])
    else:
        assert data["meta"]["returned"] == len(data["results"]) > 0
        assert data["meta"]["total"] == data["meta"]["returned"] + data["meta"]["skipped_count"]
        print("[PASS] live Year 7 polygons", [r["name"] for r in data["results"]])
