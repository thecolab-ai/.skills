#!/usr/bin/env python3
"""Check both Brisbane sign exports, point filters and incomplete records."""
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
    custom = {"last-updated-custom": today.isoformat(), "update-due-custom": (today + cli.timedelta(days=30)).isoformat()}

    def run(*args, expected=0, source=None):
        dataset = cli.DATASETS.get(args[0], cli.DATASETS["passenger"])
        rows = fixtures[dataset]
        info = dict(records_count=len(rows), publisher=cli.PUBLISHER, license="CC BY 4.0",
                    attributions=["© Brisbane City Council 2025"])
        data = dict(dataset_id=dataset, metas=dict(default=info, custom=custom))
        with patch.object(cli.nzfetch, "fetch_json", side_effect=[data, rows if source is None else source]), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main(list(args) if "--format" in args else [*args, "--json"]) == expected, out.getvalue()
        doc = json.loads(out.getvalue())
        assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["source_url"]
        if expected:
            assert doc["error"]["code"] == expected and doc["results"] == []
        return doc

    full = run("passenger")
    assert full["meta"]["returned"] == full["meta"]["total"] == 3 and not full["meta"]["partial"]
    school, = run("passenger", "--street", "Simpson", "--suburb", "BARDON")["results"]
    assert school["days_and_times"] == ":7am-9am ,SCHOOLDAYS:2pm-4pm" and school["direction"] == "Right"
    mixed, = run("commercial", "--street", "wyandra")["results"]
    assert mixed == run("passenger", "--suburb", "Teneriffe")["results"][0]
    assert mixed["days_and_times"] is None and "Commercial Vehicles 20" in mixed["restriction"]
    commercial, = run("commercial", "--suburb", "fortitude valley", "--format", "json")["results"]
    assert commercial["days_and_times"] == "MON-FRI:8am-5pm"
    box = f'{school["longitude"]},{school["latitude"]},152.98,-27.45'
    geo = run("passenger", "--bbox", box, "--format", "geojson")
    feature, = geo["features"]
    assert geo["type"] == "FeatureCollection" and feature["properties"] == school
    assert feature["geometry"]["coordinates"] == [school["longitude"], school["latitude"]]
    for args in (["taxi"], ["commercial", "--street", " "], ["passenger", "--suburb", "Bard"],
                 ["passenger", "--bbox", "NaN,0,1,1"], ["commercial", "--bbox", box, "--format", "geojson"]):
        run(*args, expected=2)
    raw = fixtures[cli.DATASETS["passenger"]]
    for bad in ([], raw[:-1], [None] * 3, {"results": raw, "next": "page2"}):
        run("passenger", source=bad, expected=6)
    for bad in (None, {}, dict(raw[0], latitude=0), dict(raw[0], parkingrestrictiontype="Other"),
                dict(raw[0], street=""), dict(raw[0], signtemporary=9)):
        altered = [bad] + raw[1:]
        meta = run("passenger", source=altered)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 2
        run("passenger", "--suburb", "Bardon", source=altered, expected=6)
    repeated = run("passenger", source=raw[:2] + raw[:1])
    assert repeated["meta"]["skipped_count"] == 2 and repeated["results"][0]["suburb"] == "MANSFIELD"
    run("passenger", source=cli.nzfetch.Blocked("403"), expected=4)
    run("commercial", source=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = run("commercial", source=cli.nzfetch.RateLimited("429", retry_after="60"), expected=4)
    assert limited["error"]["retry_after"] == "60"
    custom.update({"last-updated-custom": "2020-01-01", "update-due-custom": "2020-02-01"})
    assert "Stale" in run("passenger")["meta"]["warning"]
    custom.update({"last-updated-custom": "2099-01-01", "update-due-custom": "2099-02-01"})
    run("commercial", expected=6)


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
