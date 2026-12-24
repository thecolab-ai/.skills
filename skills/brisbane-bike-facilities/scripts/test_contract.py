#!/usr/bin/env python3
"""Check both Brisbane bicycle inventories, point filters and incomplete records."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    fixtures = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    today = cli.datetime.now(cli.AEST).date()
    custom = {"data-temporal-coverage-to-custom": today.isoformat(),
              "last-updated-custom": today.isoformat(), "update-due-custom": (today + cli.timedelta(days=30)).isoformat()}

    def run(*args, expected=0, source=None, attributions=None):
        dataset = cli.DATASETS.get(args[0], cli.DATASETS["racks"])
        rows = fixtures[dataset]
        info = dict(records_count=len(rows), publisher=cli.PUBLISHER, license="CC BY 4.0",
                    attributions=["© Brisbane City Council 2026"] if attributions is None else attributions)
        data = dict(dataset_id=dataset, metas=dict(default=info, custom=custom))
        with patch.object(cli.nzfetch, "fetch_json", side_effect=[data, rows if source is None else source]), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main(list(args) if "--format" in args else [*args, "--json"]) == expected, out.getvalue()
        doc = json.loads(out.getvalue())
        assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["source_url"]
        if expected:
            assert doc["error"]["code"] == expected and doc["results"] == []
        return doc

    full = run("racks")
    assert full["meta"]["returned"] == full["meta"]["total"] == 5 and not full["meta"]["partial"]
    rolled = run("racks", attributions=["© Brisbane City Council 2027"])
    assert rolled["meta"]["licence"] == "© Brisbane City Council 2027, CC BY 4.0"
    run("racks", attributions=["© Other Council 2027"], expected=6)
    run("racks", attributions=[], expected=6)
    shared = run("racks", "--suburb", "MILTON", "--location", "Baroona")["results"]
    assert sorted(r["capacity"] for r in shared) == [2, 5]
    assert run("racks", "--location", "Snap Fitness")["results"][0]["rack_type"] == "3 Bay rack"
    wynnum, = run("racks", "--location", "Wynnum Plaza")["results"]
    assert wynnum["rack_type"] is None and wynnum["capacity"] == 10
    assert len(run("repairs", "--suburb", "Murarrie")["results"]) == 2
    bmx, = run("repairs", "--location", "bmx", "--format", "json")["results"]
    assert bmx["suburb"] == "Fitzgibbon" and "capacity" not in bmx
    rack, = run("racks", "--suburb", "South Brisbane")["results"]
    assert rack["coordinate_conflict"] and rack["column_longitude"] == 153.0245
    box = f'{rack["longitude"]},{rack["latitude"]},153.026,-27.481'
    geo = run("racks", "--bbox", box, "--format", "geojson")
    feature, = geo["features"]
    assert geo["type"] == "FeatureCollection" and feature["properties"] == rack
    assert feature["geometry"]["coordinates"] == [rack["longitude"], rack["latitude"]]
    for args in (["bikes"], ["racks", "--location", " "], ["racks", "--suburb", "Milt"],
                 ["racks", "--bbox", "NaN,0,1,1"], ["repairs", "--bbox", box, "--format", "geojson"]):
        run(*args, expected=2)
    raw = fixtures[cli.DATASETS["racks"]]
    for bad in ([], raw[:-1], [None] * 5, {"results": raw, "next": "page2"}):
        run("racks", source=bad, expected=6)
    for bad in (None, {}, dict(raw[0], latitude=0), dict(raw[0], capacity=-1),
                dict(raw[0], location=""), dict(raw[0], geo_point_2d=raw[1]["geo_point_2d"])):
        altered = [bad] + raw[1:]
        meta = run("racks", source=altered)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 4
        run("racks", "--suburb", "Brisbane City", source=altered, expected=6)
    repeated = run("racks", source=raw[:-1] + raw[:1])
    assert repeated["meta"]["skipped_count"] == 2 and len(repeated["results"]) == 3
    run("racks", source=cli.nzfetch.Blocked("403"), expected=4)
    run("repairs", source=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = run("repairs", source=cli.nzfetch.RateLimited("429", retry_after="60"), expected=4)
    assert limited["error"]["retry_after"] == "60"
    custom.update({"data-temporal-coverage-to-custom": "2020-01-01",
                   "last-updated-custom": "2020-01-01", "update-due-custom": "2020-02-01"})
    assert "stale" in run("racks")["meta"]["warning"]
    custom.update({"last-updated-custom": "2099-01-01", "update-due-custom": "2099-02-01"})
    run("repairs", expected=6)


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
