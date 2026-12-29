#!/usr/bin/env python3
"""Check both Brisbane sign exports, point filters and incomplete records."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    fixtures = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    today = cli.datetime.now(cli.AEST).date()
    custom = {"last-updated-custom": today.isoformat(), "update-due-custom": (today + cli.timedelta(days=30)).isoformat()}

    def run(*args, expected=0, source=None, redirect=False):
        dataset = cli.DATASETS.get(args[0], cli.DATASETS["passenger"])
        rows = fixtures[dataset]
        info = dict(records_count=len(rows), publisher=cli.PUBLISHER, license="CC BY 4.0",
                    attributions=["© Brisbane City Council 2025"])
        data = dict(dataset_id=dataset, metas=dict(default=info, custom=custom))
        url = cli.BASE + dataset
        export = url + "/exports/json"
        final = export if redirect else export + "/?limit=-1"
        body = rows if source is None else source
        replies = [(json.dumps(data).encode(), "", url),
                   body if isinstance(body, Exception) else (json.dumps(body).encode(), "", final)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), \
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
    assert run("passenger", "--street", "Simpson’s Rd.", "--suburb", "Bārdon")["results"] == [school]
    streets = [dict(raw[0], street="WICKHAM TERRACE"), dict(raw[1], street="WICKHAM TERRACE EXIT"), raw[2]]
    exact = run("passenger", "--exact-street", "Wickham Tce", source=streets)
    assert [s["street"] for s in exact["results"]] == ["WICKHAM TERRACE"]
    assert run("passenger", "--street", "Wickham Tce", source=streets)["meta"]["returned"] == 2
    little = [dict(raw[0], street="LITTLE STANLEY STREET"), dict(raw[1], street="LITTLE STREET"), raw[2]]
    matches = run("passenger", "--street", "Little St", source=little)["results"]
    assert {s["street"] for s in matches} == {"LITTLE STREET", "LITTLE STANLEY STREET"}
    exact = run("passenger", "--exact-street", "Little St", source=little)
    assert [s["street"] for s in exact["results"]] == ["LITTLE STREET"]
    run("passenger", "--exact-street", "Ham", "--street", "Ham", expected=2)
    run("passenger", "--exact-street", "’", expected=2)
    run("passenger", "--asset-id", "  ", expected=2)
    run("commercial", "--asset-id", "1150563", expected=2)
    assert run("commercial", "--asset-id", "sn–10–1000–1150563")["results"] == [mixed]
    assert mixed["mixed"] and not school["mixed"]
    assert run("commercial", "--mixed")["results"] == [mixed]
    coded = [*raw[:2], dict(raw[2], parkingrestrictioncode="45", bccallocationcode="45R")]
    feature, = run("passenger", "--mixed", "--format", "geojson", source=coded)["features"]
    assert feature["properties"] == dict(mixed, parkingrestrictioncode="45", bccallocationcode="45R")
    with patch.object(cli, "lookup", return_value=run("passenger", "--mixed", source=coded)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["passenger", "--mixed"]) == 0
    assert "Restriction code 45" in out.getvalue() and "BCC sign code 45R" in out.getvalue()
    for bad in ([], raw[:-1], [None] * 3, {"results": raw, "next": "page2"}):
        run("passenger", source=bad, expected=6)
    for bad in (None, {}, dict(raw[0], latitude=0), dict(raw[0], parkingrestrictiontype="Other"),
                dict(raw[0], geo_point_2d=dict(raw[0]["geo_point_2d"], lat=float("nan"))),
                dict(raw[0], geo_point_2d=dict(raw[0]["geo_point_2d"], lon=10**400)),
                dict(raw[0], parkingrestrictioncode=[]),
                dict(raw[0], street=""), dict(raw[0], signtemporary=9)):
        altered = [bad] + raw[1:]
        meta = run("passenger", source=altered)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 2
        failed = run("passenger", "--suburb", "Bardon", source=altered, expected=6)
        assert failed["meta"]["skipped"] == meta["skipped"] and failed["meta"]["skipped_count"] == 1
        assert (raw[0]["assetid"] if bad else "row 1") in failed["error"]["message"]
    repeated = run("passenger", source=raw[:2] + raw[:1])
    assert repeated["meta"]["skipped_count"] == 2 and repeated["results"][0]["suburb"] == "MANSFIELD"
    with patch.object(cli, "lookup", return_value=repeated), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["passenger"]) == 0
    assert "Skipped signs 2" in out.getvalue() and raw[0]["assetid"] in out.getvalue()
    run("passenger", source=cli.nzfetch.Blocked("403"), expected=4)
    run("commercial", source=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = run("commercial", source=cli.nzfetch.RateLimited("429", retry_after="60"), expected=4)
    assert limited["error"]["retry_after"] == "60"
    custom.update({"last-updated-custom": "2020-01-01", "update-due-custom": "2020-02-01"})
    assert "Stale" in run("passenger")["meta"]["warning"]
    for kind in ("passenger", "commercial"):
        fixtures[cli.DATASETS[kind]] = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
        empty = run(kind)
        assert empty["results"] == [] and "listed" in empty["meta"]["warning"]
        run(kind, redirect=True, expected=6)
        run(kind, source={"results": [], "next": "page2"}, expected=6)
    custom.update({"last-updated-custom": "2099-01-01", "update-due-custom": "2099-02-01"})
    run("commercial", expected=6)


def check_catalogue_flags():
    url = cli.BASE + cli.DATASETS["commercial"]
    for flags in ({"links": {"next": "page2"}}, {"links": [{"rel": "next", "href": "page2"}]},
                  {"data_visible": "false"}):
        body = json.dumps(dict(flags, metas={"default": {"records_count": 0}})).encode()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", url)):
            with TestCase().assertRaises(ValueError):
                cli.fetch_json(url)


if __name__ == "__main__":
    check_catalogue_flags()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
