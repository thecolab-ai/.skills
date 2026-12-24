#!/usr/bin/env python3
"""Check artwork assets offline and read the complete inventory live."""
import json
from pathlib import Path
from unittest.mock import patch

import cli


def offline(*args, change=None):
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    columns = [dict(fieldName=name) for name in cli.REQUIRED + cli.OPTIONAL + ("the_geom",)]
    columns[0]["cachedContents"] = dict(null="0", non_null=str(len(rows)))
    view = dict(id=cli.DATASET, columns=columns, rowsUpdatedAt=1791507835)
    if change:
        change(view, rows)
    with patch.object(cli, "fetch", side_effect=[view, rows]), patch.object(cli.time, "sleep"):
        return cli.lookup(args)


def check_fixtures():
    assert offline("--match", "ArtWork")["results"] == offline()["results"]
    works = offline("--suburb", "jacka", "--match", "Lump Studio")["results"]
    assert works[0]["asset_name"] == works[1]["asset_name"]
    assert [r["asset_id"] for r in works] == ["ARTW1677", "ARTW1678"]
    assert offline("--match", "blue poles")["results"][0]["artist"] is None
    mural, = offline("--match", "mural")["results"]
    assert mural["artist"] is None and mural["material"] == "PAINT"
    geo = offline("--format", "geojson", "--bbox", "149.030,-35.287,149.031,-35.286")
    feature, = geo["features"]
    assert feature["properties"]["asset_id"] == "ARTW1538"
    assert feature["geometry"]["coordinates"] == [149.030644068725, -35.286310975771]
    for args in [("--suburb", "unknown"), ("--bbox", "0,0,1,1"), ("--match", " "), ("--bbox", "nan,0,1,1")]:
        assert offline(*args)["error"]["code"] == 2
    assert offline(change=lambda v, r: v.update(rowsUpdatedAt=1760000000))["meta"]["stale"]
    for change in (lambda v, r: r.clear(), lambda v, r: r.pop(), lambda v, r: v["columns"].pop(),
                   lambda v, r: v.update(rowsUpdatedAt=4102444800), lambda v, r: r.extend(r * 400)):
        assert offline(change=change)["error"]["code"] == 6
    for change in (lambda v, r: r[0].update(asset_id=r[1]["asset_id"]),
                   lambda v, r: r[0]["the_geom"].update(coordinates=[-35, 149]),
                   lambda v, r: r[0].pop("operational_state"),
                   lambda v, r: r[0].update(last_edited_date="2099-01-01T00:00:00Z")):
        data = offline(change=change)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] in (1, 2)
        assert len(data["results"]) + data["meta"]["skipped_count"] == 5
        assert offline("--match", "mural", change=change)["error"]["code"] == 6
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "fetch", side_effect=exc):
            failure = cli.lookup([])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "30"


def main():
    check_fixtures()
    print("[PASS] fixture: artist, repeated names, points, damaged rows, truncation and outages")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"])
        return 1
    meta = data["meta"]
    assert meta["paging_complete"] and len(data["results"]) + meta["skipped_count"] == meta["total"]
    print("[PASS] live", meta["returned"], "artworks, skipped", meta["skipped_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
