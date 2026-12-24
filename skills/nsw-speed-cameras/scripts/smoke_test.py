#!/usr/bin/env python3
"""Check the location join, notice coverage, geometry and public data feeds."""
import argparse
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def exercise_fixtures(suburb="Milsons Point"):
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    page, raw, geo = sample["page"], sample["csv"], sample["geo"]

    def run(code, *args, html=page, csv=raw, collection=geo, error=None):
        output = io.StringIO()
        with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_text",
                                                  side_effect=error or [html, csv, json.dumps(collection)]):
            assert cli.main(args) == code, output.getvalue()
        result = json.loads(output.getvalue())
        assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"] == cli.PAGE
        if code:
            assert not result["results"] and result["error"]["code"] == code
        return result

    meta = run(0, "--json")["meta"]
    assert meta["total"] == 5 and meta["unmapped"] == 1 and meta["partial"] and meta["data_date"] is None
    assert run(0, "--suburb", "Parramatta", "--kind", "red-light", "--format=json")["meta"]["returned"] == 2
    tunnel, = run(0, "--council", "sydney", "--suburb", suburb, "--format", "json")["results"]
    assert tunnel["id"] == "9800" and tunnel["geometry"]["type"] == "LineString"
    missing, = run(0, "--road", "Parry", "--format", "geojson")["features"]
    assert missing["geometry"] is None and missing["properties"]["note"] == "Added December 2026"
    feature, = run(0, "--bbox", "151.0333,-33.9073,151.0334,-33.9072", "--format=geojson")["features"]
    assert feature["properties"]["school_zone"] and feature["properties"]["id"] == "7155"
    geom = dict(type="MultiLineString", coordinates=[[[1, 1], [1, 4]], [[1, 3], [4, 3]]])
    assert cli.intersects(geom, (2, 2, 3, 3)) and not cli.intersects(geom, (2, 4, 3, 5))
    run(2, "--road", " ", "--json")
    run(2, "--suburb", "unknown", "--format=json")
    run(2, "--kind", "mobile", "--format", "json")
    run(2, "--bbox", "1,nan,3,4", "--format=geojson")
    for bad in ("", raw.replace("objectPublicID", "code"), raw.replace("TRUE", "?"), raw.replace("7107", "7249")):
        run(6, "--json", csv=bad)
    for bad in ({}, dict(geo, next=2), dict(geo, features=[]), dict(geo, features=geo["features"][1:]),
                dict(geo, features=geo["features"] * 2)):
        run(6, "--json", collection=bad)
    header, none = raw.splitlines()[0] + "\n", dict(geo, features=[])
    only = run(0, "--json", csv=header, collection=none)
    assert only["meta"]["total"] == only["meta"]["unmapped"] == 1
    start, end = page.index(" Please note"), page.index("<iframe")
    bare = page[:start] + page[end:]
    for args in (["--json"], ["--road", "Parry", "--json"], ["--format", "geojson"]):
        empty = run(0, *args, html=bare, csv=header, collection=none)
        assert not (empty.get("features") or empty.get("results")) and "any camera operates is unknown" in empty["meta"]["warning"]
    text = io.StringIO()
    with redirect_stdout(text), patch.object(cli.nzfetch, "fetch_text", side_effect=[bare, header, json.dumps(none)]):
        assert cli.main([]) == 0
    assert "any camera operates is unknown" in text.getvalue()
    for csv, collection in ((raw, none), (header, geo), (header, dict(geo, features=None)), (header, dict(none, error="offline")),
                            ("", none)):
        run(6, "--json", html=bare, csv=csv, collection=collection)
    run(6, "--json", html=page.replace("</html>", '<a href="?p=2">Next</a></html>'))
    run(6, "--json", html=page.replace("COMMENT", "LOCATION"))
    run(6, "--json", html=page[:-10])
    run(4, "--json", error=cli.nzfetch.Blocked("403"))
    run(5, "--json", error=cli.nzfetch.FetchError("timeout"))
    assert run(4, "--json", error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"


if __name__ == "__main__":
    exercise_fixtures()
    try:
        data = cli.lookup(argparse.Namespace(bbox=None, road=None, suburb=None, council=None, kind=None, format="json"))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert data["meta"]["total"] == len(data["results"]) > 0
        print("[PASS] live", len(data["results"]), "listings including", data["meta"]["unmapped"], "unmapped")
