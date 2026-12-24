#!/usr/bin/env python3
"""Exercise all three layouts and one live inventory."""
import json
from pathlib import Path
from unittest.mock import patch

import cli


def offline(kind, *args, change=None):
    dataset, _, details = cli.TABLES[kind]
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures" / f"{dataset}.json").read_text())
    columns = [dict(fieldName=name) for name in (*cli.REQUIRED, *details, "the_geom")]
    columns[0]["cachedContents"] = dict(null="0", non_null="2")
    view = dict(id=dataset, columns=columns, rowsUpdatedAt=1797441016)
    if change:
        change(view, rows)
    with patch.object(cli, "fetch", side_effect=[view, rows]), patch.object(cli.time, "sleep"):
        return cli.lookup([kind, *args])


def check_fixtures():
    toilets = offline("toilets", "--suburb", "belconnen")["results"]
    assert toilets[0]["asset_id"] == "TOLT1" and "AEDT 7AM TO 10PM" in toilets[0]["toilet_access"]
    fountain = offline("fountains", change=lambda v, r: r[0].pop("dog_bowl"))["results"][0]
    assert fountain["operational_state"] == "INACTIVE" and fountain["dog_bowl"] is None
    geo = offline("barbecues", "--format", "geojson", "--bbox", "149.06,-35.42,149.08,-35.40")
    assert geo["features"][0]["properties"]["asset_id"] == "BBQ102"
    assert geo["features"][0]["geometry"]["coordinates"] == [149.069799655439, -35.408412960819]
    assert offline("toilets", "--suburb", "unknown")["error"]["code"] == 2
    assert offline("toilets", "--bbox", "0,0,1,1")["error"]["code"] == 2
    assert offline("toilets", "--bbox", "nan,0,1,1")["error"]["code"] == 2
    assert offline("toilets", change=lambda v, r: v.update(rowsUpdatedAt=1780000000))["meta"]["stale"]
    for change in (lambda v, r: r.clear(), lambda v, r: r.pop(), lambda v, r: v["columns"].pop(),
                   lambda v, r: r[0].update(asset_id=r[1]["asset_id"]),
                   lambda v, r: r[1]["the_geom"].update(coordinates=[-35, 149]),
                   lambda v, r: r[1].pop("operational_state")):
        failure = offline("barbecues", change=change)
        assert failure["error"]["code"] == 6 and not failure["results"]
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "fetch", side_effect=exc):
            failure = cli.lookup(["toilets"])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "30"


def main():
    check_fixtures()
    print("[PASS] fixture: inventory fields, filtering, incomplete data and outages")
    data = cli.lookup(["toilets"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"])
        return 1
    assert data["meta"]["paging_complete"] and len(data["results"]) == data["meta"]["total"] > 0
    print("[PASS] live toilet assets", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
