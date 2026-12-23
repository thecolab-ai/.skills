#!/usr/bin/env python3
"""Deterministic feature-query checks using captured public LINZ polygons."""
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
    spec = importlib.util.spec_from_file_location("linz_spatial_cli", root / "scripts/cli.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    calls = []
    captured = ("primary-parcels", "building-outlines")

    def fetch(url, params=None):
        calls.append((url, copy.deepcopy(params)))
        for dataset in captured:
            source = fixture["datasets"][dataset]
            features = copy.deepcopy(source["response"]["features"])
            for feature in features:  # the capture was trimmed of a few fields
                feature["properties"] = {**dict.fromkeys(module.LAYER_FIELDS[dataset]), **feature["properties"]}
            if url == source["source_url"]:
                fields = [{"name": name} for name in features[0]["properties"]]
                return {**copy.deepcopy(source["metadata"]), "fields": fields}
            if url == source["source_url"] + "/query":
                ids = [feature["properties"]["OBJECTID"] for feature in features]
                if params.get("returnIdsOnly") == "true":
                    # The capture holds three features; stand-in IDs make up the real total.
                    return {"objectIds": ids + [10**9 + i for i in range(source["count"]["count"] - len(ids))]}
                wanted = {int(value) for value in params["objectIds"].split(",")}
                return {"type": "FeatureCollection",
                        "features": [f for f in features if f["properties"]["OBJECTID"] in wanted]}
        raise AssertionError(f"unexpected URL {url}")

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

    with patch.object(module, "arcgis_get", fetch), patch.object(module, "PAGE_SIZE", 2):
        for dataset in captured:
            calls.clear()
            common = ["features", dataset, "--bbox", fixture["bbox"], "--limit", "3", "--json"]
            data = run(common + ["--format", "geojson"])
            assert data["type"] == "FeatureCollection" and data["returned"] == 3 and data["truncated"]
            assert data["total_matching"] == fixture["datasets"][dataset]["count"]["count"]
            assert data["features"][0]["geometry"] == fixture["datasets"][dataset]["response"]["features"][0]["geometry"]
            assert data["features"][0]["properties"]["publisher"] == "Toitū Te Whenua LINZ"
            assert data["licence"] == "CC BY 4.0" and data["latest_data"].endswith("Z") and data["retrieved_at"].endswith("Z")
            queries = [p for u, p in calls if u.endswith("/query")]
            assert len(queries) == 3 and queries[0]["geometryType"] == "esriGeometryEnvelope" and queries[0]["inSR"] == 4326
            assert [len(p["objectIds"].split(",")) for p in queries if "objectIds" in p] == [2, 1]
            normal = run(common)
            assert normal["kind"] == "features" and len(normal["records"]) == 3
            # Regression: a refresh after the IDs were listed could swap in other parcels under the same IDs.
            seen = []

            def refreshed(url, params=None):
                reply = fetch(url, params)
                if "editingInfo" in reply:
                    seen.append(url)
                    reply["editingInfo"] = {mark: 1_790_000_000_000 + len(seen) * 1000} if mark else {}
                return reply
            for mark, code, text in (("dataLastEditDate", 5, "try again"), ("lastEditDate", 5, "try again"), (None, 6, "last edited")):
                with patch.object(module, "arcgis_get", refreshed):
                    assert text in run(common, code), mark
            # Regression: an empty answer was given without looking for a refresh.
            nothing = lambda source: lambda url, params=None: {"objectIds": []} if (params or {}).get("returnIdsOnly") else source(url, params)
            mark = "dataLastEditDate"
            with patch.object(module, "arcgis_get", nothing(refreshed)):
                assert "try again" in run(common, 5)
            with patch.object(module, "arcgis_get", nothing(fetch)):
                assert run(common)["total_matching"] == 0
            print(f"[PASS] fixture LINZ {dataset} server bbox, paging, GeoJSON and provenance")
    with patch.object(module, "arcgis_get", lambda url, params=None: {"name": url.split("/")[-3]}):
        layers = run(["feature-layers", "--json"])
        assert len(layers["layers"]) == len(module.FEATURE_LAYERS) + 1 and layers["layers"][-1]["status"] == "unsupported"
        assert fixture["datasets"]["directory_services"] == ["LINZ_NZ_Primary_Parcels"]
        assert "not published" in run(["features", "parcels", "--bbox", fixture["bbox"], "--json"], 7)
        print("[PASS] contract LINZ NZ Parcels cannot silently substitute primary parcels")
        for bbox in ("174,-36,173,-35", "nan,-36,175,-35", "174,-36,175", "166,-48,180,-33"):
            run(["features", "primary-parcels", "--bbox", bbox], 2)
        run(["features", "primary-parcels", "--bbox", fixture["bbox"], "--limit", "2001"], 2)
        print("[PASS] contract LINZ bounded inputs fail cleanly")

    # A rejected query means the mirror has changed (6); only trouble at the service is an outage (5).
    for error, expected in (({"message": "Invalid URL", "details": []}, 6), ({"code": 400, "message": "Invalid field"}, 6), ({"code": 500}, 5)):
        with patch.object(module.nzfetch, "fetch_json", return_value={"error": error}), contextlib.redirect_stderr(io.StringIO()):
            try:
                module.arcgis_get(module.MIRROR)
                raise AssertionError("ArcGIS error was accepted")
            except SystemExit as exc:
                assert exc.code == expected, (error, exc.code)
    # Regression: the same address twice can be answered from a saved copy, so the check for a refresh saw nothing.
    with patch.object(module.nzfetch, "fetch_json", return_value={}) as asked:
        for _ in range(2):
            module.arcgis_get(module.MIRROR, {"f": "json"})
        assert asked.call_args_list[0].args[0] != asked.call_args_list[1].args[0], asked.call_args_list
    with patch.object(module, "arcgis_get", side_effect=[fetch(module.MIRROR + module.FEATURE_LAYERS["primary-parcels"]), {"objectIds": [1]}, {"type": "FeatureCollection", "features": []}]):
        run(["features", "primary-parcels", "--bbox", fixture["bbox"], "--json"], 6)
    print("[PASS] contract LINZ ArcGIS errors and missing feature pages fail explicitly")


if __name__ == "__main__":
    run_spatial_tests()
