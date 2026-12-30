#!/usr/bin/env python3
"""Check both Brisbane bicycle inventories, point filters and incomplete records."""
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
    custom = {"data-temporal-coverage-to-custom": today.isoformat(),
              "last-updated-custom": today.isoformat(), "update-due-custom": (today + cli.timedelta(days=30)).isoformat()}

    def run(*args, expected=0, source=None, attributions=None, redirect=False):
        dataset = cli.DATASETS.get(args[0], cli.DATASETS["racks"])
        rows = fixtures[dataset]
        info = dict(records_count=len(rows), publisher=cli.PUBLISHER, license="CC BY 4.0",
                    attributions=["© Brisbane City Council 2026"] if attributions is None else attributions)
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
    assert len(run("racks", "--location", "36 Baroona Rd.")["results"]) == 2
    aliases = [dict(r, suburb=s) for r, s in zip(raw, (
        "St. Lucia", "St Lucia", "Mt Gravatt", "Mount Gravatt", "Grennslopes"))]
    for suburb, expected in (("St Lucia", 2), ("St. Lūcia", 2), ("Mt. Gravatt", 2),
                             ("Mount Gravatt", 2), ("Greenslopes", 1)):
        found = run("racks", "--suburb", suburb, source=aliases)["results"]
        assert len(found) == expected
        if suburb == "Greenslopes":
            assert found[0]["suburb"] == "Grennslopes"
    assert len(run("racks", "--location", "Baroona Road", source=[
        dict(r, address="36 Baroona Rd") if r["suburb"] == "Milton" else r for r in raw])["results"]) == 2
    junction = [dict(raw[0], address="Waterworks Rd near Hilder Rd"), *raw[1:]]
    for query in ("Waterworks Rd", "Waterworks Road", "Hilder Rd."):
        record, = run("racks", "--location", query, source=junction)["results"]
        assert record["address"] == junction[0]["address"]
    for address, query in (("284 St Vincents Rd", "St. Vincents Road"),
                           ("510 St Pauls Terrace", "St Pauls Tce"),
                           ("254 Saint Pauls Terrace", "St Pauls Tce"),
                           ("Sir Fred Schonell Drive, St Lucia", "St. Lū"),
                           ("61 St Leonards St", "St Leonards Street"),
                           ("Brunswick St Station", "Brunswick Street Station")):
        sample = [dict(raw[0], address=address), *raw[1:]]
        record, = run("racks", "--location", query, source=sample)["results"]
        assert record["address"] == address
    run("racks", "--location", "Street Pauls",
        source=[dict(raw[0], address="510 St Pauls Terrace"), *raw[1:]], expected=2)
    for label, suburb in (("Upper Mount Gravat", "Upper Mt Gravatt"), ("Michelton", "Mitchelton"),
                          ("Tenneriffe", "Teneriffe"), ("Stone Corner", "Stones Corner"),
                          ("Yeerongapilly", "Yeerongpilly"), ("Doonlandella", "Doolandella")):
        row, = run("racks", "--suburb", suburb, source=[dict(raw[0], suburb=label), *raw[1:]])["results"]
        assert row["suburb"] == label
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
    with patch.object(cli, "lookup", return_value=repeated), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["racks"]) == 0
    assert "Skipped 2" in out.getvalue() and "Row 1 4" in out.getvalue()
    run("racks", source=cli.nzfetch.Blocked("403"), expected=4)
    run("repairs", source=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = run("repairs", source=cli.nzfetch.RateLimited("429", retry_after="60"), expected=4)
    assert limited["error"]["retry_after"] == "60"
    custom.update({"data-temporal-coverage-to-custom": "2020-01-01",
                   "last-updated-custom": "2020-01-01", "update-due-custom": "2020-02-01"})
    assert "stale" in run("racks")["meta"]["warning"]
    for kind in ("racks", "repairs"):
        fixtures[cli.DATASETS[kind]] = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
        empty = run(kind)
        assert empty["results"] == [] and "listed" in empty["meta"]["warning"]
        run(kind, redirect=True, expected=6)
        run(kind, source={"results": [], "next": "page2"}, expected=6)
    custom.update({"last-updated-custom": "2099-01-01", "update-due-custom": "2099-02-01"})
    run("repairs", expected=6)


def check_catalogue_flags():
    url = cli.BASE + cli.DATASETS["racks"]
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
