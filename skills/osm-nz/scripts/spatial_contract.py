#!/usr/bin/env python3
"""Deterministic tag-query checks using captured public OSM fences."""
import contextlib
import copy
import importlib.util
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch


def run_spatial_tests():
    root = Path(__file__).resolve().parents[1]
    fixture = json.loads((root / "tests/fixtures/spatial.json").read_text())
    spec = importlib.util.spec_from_file_location("osm_spatial_cli", root / "scripts/cli.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    queries = []

    def fetch(query):
        queries.append(query)
        return copy.deepcopy(fixture["response"])

    def run(argv, expect=0):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", ["cli.py", *argv]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                module.main()
                code = 0
            except SystemExit as exc:
                code = exc.code
        assert code == expect, (argv, code, err.getvalue())
        assert "Traceback" not in err.getvalue()
        return json.loads(out.getvalue()) if code == 0 else err.getvalue()

    common = ["query", "--bbox", fixture["bbox"], "--tag", "barrier=fence", "--limit", "2", "--json"]
    with patch.object(module, "fetch_overpass", fetch):
        data = run(common)
        assert data["count"] == 2 and data["truncated"] is True
        assert data["records"][0]["osm_id"] == fixture["response"]["elements"][0]["id"]
        assert data["records"][0]["tags"] == {"barrier": "fence"}
        assert data["latest_data"] == fixture["response"]["osm3s"]["timestamp_osm_base"]
        assert data["records"][0]["licence"] == "ODbL 1.0" and data["retrieved_at"].endswith("Z")
        assert 'nwr["barrier"="fence"](-36.905,174.735,-36.875,174.745)' in queries[-1]
        assert "out center tags 3;" in queries[-1]
        geojson = run(common + ["--format", "geojson"])
        assert geojson["type"] == "FeatureCollection" and len(geojson["features"]) == 2
        assert geojson["features"][0]["geometry"]["coordinates"] == [data["records"][0]["lon"], data["records"][0]["lat"]]
        run(common + ["--tag", "repair=*"])
        assert '["barrier"="fence"]["repair"]' in queries[-1]
        run(["query", "--area", "3602094141", "--tag", "amenity=recycling", "--json"])
        assert "area(3602094141)->.searchArea" in queries[-1] and "(area.searchArea)" in queries[-1]
        print("[PASS] fixture OSM unnamed tags, bbox/area filters, wildcard, truncation and GeoJSON")
        for args in (["--tag", 'amenity"];', "--bbox", fixture["bbox"]],
                     ["--tag", "shop=", "--bbox", fixture["bbox"]],
                     ["--tag", "repair=*", "--bbox", "nan,-36,175,-35"],
                     ["--tag", "repair=*", "--bbox", "174,-36,173,-35"],
                     ["--tag", "repair=*", "--bbox", fixture["bbox"], "--limit", "101"]):
            run(["query", *args], 2)
        escaped = module.build_tag_query([("name", 'x";out;\\')], module.bbox_value(fixture["bbox"]), None, 2)
        assert '["name"="x\\\";out;\\\\"]' in escaped
        print("[PASS] contract OSM invalid inputs and QL literal escaping")

    captured = {}
    def network(url, **kwargs):
        captured.update(kwargs)
        return copy.deepcopy(fixture["response"])
    with patch.object(module.nzfetch, "fetch_json", network):
        assert module.fetch_overpass("query")["elements"]
    assert captured["timeout"] == 10 and captured["max_bytes"] == 8 * 1024 * 1024
    assert captured.get("allowed_hosts") == {"overpass-api.de"}
    assert captured.get("expect_json") is True
    for incomplete in ({"elements": [], "remark": "runtime error: Query timed out"}, {"error": "bad schema"}):
        with patch.object(module.nzfetch, "fetch_json", return_value=incomplete), contextlib.redirect_stderr(io.StringIO()):
            try:
                module.fetch_overpass("query")
                raise AssertionError("incomplete response was accepted")
            except SystemExit as exc:
                assert exc.code != 0
    with patch.object(
        module.nzfetch,
        "fetch_json",
        side_effect=module.nzfetch.RateLimited("HTTP 429 from overpass-api.de"),
    ), contextlib.redirect_stderr(io.StringIO()):
        try:
            module.fetch_overpass("query")
            raise AssertionError("RateLimited was not caught")
        except SystemExit as exc:
            assert exc.code != 0
    print("[PASS] contract OSM timeout, byte cap, allowlist and incomplete-source errors")

    # Nearby valid fixture + malformed element / NaN / bool coord regressions
    nearby_valid = {
        "elements": [
            {
                "type": "node",
                "id": 101,
                "lat": -36.8485,
                "lon": 174.7633,
                "tags": {
                    "name": "Aotea Cafe",
                    "amenity": "cafe",
                    "addr:housenumber": "1",
                    "addr:street": "Queen St",
                    "addr:city": "Auckland",
                },
            },
            {
                "type": "way",
                "id": 202,
                "center": {"lat": -36.8490, "lon": 174.7640},
                "tags": {"name": "Albert Park", "leisure": "park"},
            },
            {
                "type": "node",
                "id": 303,
                "lat": float("nan"),
                "lon": 174.7633,
                "tags": {"name": "NaN Cafe", "amenity": "cafe"},
            },
            {
                "type": "node",
                "id": 304,
                "lat": True,
                "lon": 174.7633,
                "tags": {"name": "Bool Cafe", "amenity": "cafe"},
            },
        ],
        "osm3s": {"timestamp_osm_base": "2026-10-08T00:00:00Z"},
    }
    with patch.object(module, "fetch_overpass", return_value=nearby_valid):
        nearby = run(["nearby", "-36.8485", "174.7633", "--radius", "1000", "--json"])
        assert nearby["count"] == 2
        assert [r["name"] for r in nearby["results"]] == ["Aotea Cafe", "Albert Park"]
        assert nearby["results"][0]["address"] == "1, Queen St, Auckland"
    for bad_nearby in (
        {"elements": ["not-a-dict"]},
        {"elements": [{"type": "node", "id": 1, "lat": -36.85, "lon": 174.76, "tags": "bad"}]},
        {"elements": [{"type": "way", "id": 2, "center": "bad", "tags": {"name": "X"}}]},
    ):
        with patch.object(module, "fetch_overpass", return_value=bad_nearby):
            run(["nearby", "-36.8485", "174.7633", "--json"], 1)
    for bad_query in (
        {"elements": [{"type": "node", "id": True, "lat": -36.85, "lon": 174.76, "tags": {"barrier": "fence"}}]},
        {"elements": [{"type": "node", "id": 1, "lat": float("nan"), "lon": 174.76, "tags": {"barrier": "fence"}}]},
        {"elements": [{"type": "node", "id": 1, "lat": True, "lon": 174.76, "tags": {"barrier": "fence"}}]},
    ):
        with patch.object(module, "fetch_overpass", return_value=bad_query):
            run(common, 1)
    assert module.haversine_m(0.0, 0.0, 0.0, 180.0) > 20_000_000
    print("[PASS] contract OSM nearby guards, non-finite/bool coords and antipodal haversine")


if __name__ == "__main__":
    run_spatial_tests()
