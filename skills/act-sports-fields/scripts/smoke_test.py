#!/usr/bin/env python3
"""Exercise field records and one live inventory."""
import json
from pathlib import Path
from unittest.mock import patch

import cli


def offline(*args, change=None, count="2", paged=False):
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/fields.json").read_text())
    if change:
        change(rows)
    summary = {"count": count, "max_updated_at": rows[0][":updated_at"]}
    if paged:
        summary["next"] = 2
    with patch.object(cli, "fetch", side_effect=[[summary], rows]), patch.object(cli.time, "sleep"):
        return cli.lookup(args)


def check_fixtures():
    assert offline(paged=True)["error"]["code"] == 6
    data = offline("--suburb", "Weetangera", "--field", "101")
    record, = data["results"]
    assert record["asset_id"] == "SFLD547" and record["width"] == "62"
    assert record["length"] == "90" and record["last_edited_date"] is None
    net, = offline("--ground", "O'Connor", "--sport", "nets")["results"]
    assert net["asset_id"] == "FACI169" and net["field_number"] is None and net["length"] is None
    geo = offline("--format", "geojson")
    assert geo["features"][0]["geometry"]["type"] == "MultiPolygon"
    assert "intersects" in cli.endpoint("count(*)", (149, -36, 150, -35))
    assert offline("--suburb", "unknown")["error"]["code"] == 2
    assert offline("--bbox", "nan,0,1,1")["error"]["code"] == 2
    assert offline(count="3")["error"]["code"] == 6
    def old(rows):
        for row in rows:
            row[":updated_at"] = "2024-01-01T00:00:00Z"
    assert offline(change=old)["meta"]["stale"]
    for change in (lambda r: r.pop(), lambda r: r[0].update(asset_id=r[1]["asset_id"])):
        failure = offline("--format", "geojson", change=change)
        assert failure["error"]["code"] == 6 and not failure["results"]
    for change in (lambda r: r[0].pop("length_unit"),
                   lambda r: r[0]["the_geom"]["coordinates"][0][0].pop(),
                   lambda r: r[1].pop("operational_state")):
        partial = offline("--format", "geojson", change=change)
        assert partial["meta"]["skipped"] == 1 and len(partial["features"]) == 1
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "fetch", side_effect=exc):
            failure = cli.lookup([])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "30"


def main():
    check_fixtures()
    print("[PASS] fixture: inventory fields, filtering, incomplete data and outages")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"])
        return 1
    skipped = data["meta"].get("skipped", 0)
    assert data["meta"]["paging_complete"] and len(data["results"]) + skipped == data["meta"]["total"] > 0
    print("[PASS] live field assets", len(data["results"]), "skipped", skipped)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
