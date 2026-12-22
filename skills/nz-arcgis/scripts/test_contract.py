#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def run_regression_checks():
    """Regression checks for robots-disallowed host enforcement, OID casing, and strict JSON."""
    import cli

    tiled_root = cli.REGISTRY["akl"]["roots"][1]
    tiled_svc = tiled_root + "/Synthetic_DEM/ImageServer"
    tiled_svc_upper = tiled_svc.replace("tiledimageservices1.arcgis.com", "TILEDIMAGESERVICES1.ARCGIS.COM")
    tiled_layer = tiled_root + "/Synthetic_DEM/FeatureServer/0"

    # 1. Direct refusal across all commands targeting tiledimageservices1.arcgis.com
    disallowed_commands = [
        (["services", "akl", "--root", "1"], tiled_root),
        (["search", "dem", "--org", "akl", "--root", "1"], tiled_root),
        (["layers", "akl", tiled_svc], tiled_svc),
        (["layers", "akl", tiled_svc_upper], tiled_svc),
        (["describe", tiled_svc], tiled_svc),
        (["describe", tiled_layer], tiled_layer),
        (["count", tiled_layer], tiled_layer),
        (["query", tiled_layer], tiled_layer),
    ]
    for argv, expected_url in disallowed_commands:
        for machine in (False, True):
            out, err = io.StringIO(), io.StringIO()
            with (
                patch.object(cli, "fetch", side_effect=AssertionError(f"disallowed host reached fetch: {argv}")),
                patch.object(cli.urllib.request, "build_opener", side_effect=AssertionError(f"disallowed host reached network: {argv}")),
                contextlib.redirect_stdout(out),
                contextlib.redirect_stderr(err),
            ):
                code = cli.main(argv + (["--json"] if machine else []))
            assert code == 7, (argv, machine, code, out.getvalue(), err.getvalue())
            if machine:
                payload = json.loads(out.getvalue())
                assert payload["results"] == [], payload
                assert payload["error"]["type"] == "unsupported_operation", payload
                assert payload["error"]["reason"] == "robots_disallowed", payload
                assert "robots.txt disallows all" in payload["error"]["message"], payload
                assert payload["meta"]["source_url"] == expected_url, payload
                assert not err.getvalue()
            else:
                assert not out.getvalue()
                assert "robots.txt disallows all" in err.getvalue()

    # Direct Python helper calls also refuse before network access
    with patch.object(cli.urllib.request, "build_opener", side_effect=AssertionError("disallowed host reached network")):
        for call in (
            lambda: cli.validate_url(tiled_root, "directory"),
            lambda: cli.validate_url(tiled_svc, "service"),
            lambda: cli.validate_url(tiled_layer, "layer"),
            lambda: cli.fetch(tiled_root, kind="directory"),
            lambda: cli.service_layers(tiled_svc),
        ):
            try:
                call()
            except cli.ClientError as exc:
                assert exc.code == 7 and exc.category == "robots_disallowed", (exc.code, exc.category, str(exc))
            else:
                raise AssertionError("robots-disallowed host was accepted")

    # 2. Multi-root akl services/search must skip tiledimageservices1 without fetching it,
    #    record it in failed_directories, and still discover allowed Auckland Council roots.
    visited_urls = []
    akl_allowed_root0 = cli.REGISTRY["akl"]["roots"][0]
    akl_allowed_root2 = cli.REGISTRY["akl"]["roots"][2]

    def multi_root_fetch(url, params=None, **kwargs):
        assert "tiledimageservices1.arcgis.com" not in url.lower(), f"disallowed host crawled: {url}"
        visited_urls.append(url)
        if url == akl_allowed_root0:
            return {"services": [{"name": "Stormwater_Pipe", "type": "FeatureServer"}], "folders": []}
        if url == akl_allowed_root2:
            return {"services": [{"name": "Catchments", "type": "MapServer"}], "folders": []}
        if url.endswith("/Stormwater_Pipe/FeatureServer"):
            return {"layers": [{"id": 0, "name": "Stormwater Pipe"}]}
        if url.endswith("/Catchments/MapServer"):
            return {"layers": [{"id": 0, "name": "Catchments"}]}
        return {"services": [], "folders": []}

    with patch.object(cli, "fetch", multi_root_fetch):
        svc_res = cli.execute(cli.parser().parse_args(["services", "akl", "--max-requests", "10", "--json"]))
    assert not any("tiledimageservices1.arcgis.com" in u for u in visited_urls)
    assert svc_res["truncated"] is True
    assert any(
        f["source_url"] == tiled_root and f["type"] == "unsupported_operation" and "robots.txt disallows all" in f["message"]
        for f in svc_res["failed_directories"]
    ), svc_res["failed_directories"]
    assert {r["name"] for r in svc_res["results"]} >= {"Stormwater_Pipe", "Catchments"}

    visited_urls.clear()
    with patch.object(cli, "fetch", multi_root_fetch):
        search_res = cli.execute(cli.parser().parse_args(["search", "stormwater", "--org", "akl", "--max-requests", "10", "--json"]))
    assert not any("tiledimageservices1.arcgis.com" in u for u in visited_urls)
    assert search_res["truncated"] is True
    assert any(f["source_url"] == tiled_root for f in search_res["failed_directories"])
    assert any(r["name"] == "Stormwater_Pipe" for r in search_res["results"])

    # Neighbouring valid allowed hosts still validate cleanly
    for valid_url, kind in [
        (akl_allowed_root0 + "/Stormwater_Pipe/FeatureServer/0", "layer"),
        (akl_allowed_root2 + "/Catchments/MapServer/0", "layer"),
        (cli.REGISTRY["akl"]["roots"][-1] + "/PC120Revised_PROD_Precincts/MapServer", "service"),
        (cli.REGISTRY["at"]["roots"][0] + "/PJ_Roadworks_MS/FeatureServer/0", "layer"),
    ]:
        org, canonical = cli.validate_url(valid_url, kind)
        assert canonical == valid_url and org in {"akl", "at"}

    print("[PASS] regression robots-disallowed host enforcement across services/search/layers/describe/count/query")

    # 3. Case-insensitive OID lookup in query_layer() on --format json, csv, and geojson
    at_layer = cli.REGISTRY["at"]["roots"][0] + "/PJ_Roadworks_MS/FeatureServer/0"
    oid_variants = [
        ("OBJECTID", "objectid", "json"),
        ("OBJECTID", "ObjectID", "json"),
        ("objectid", "OBJECTID", "json"),
        ("FID", "fid", "json"),
        ("OBJECTID", "objectid", "csv"),
        ("OBJECTID", "OBJECTID", "json"),  # neighbouring exact-case valid input
        ("OBJECTID", "objectid", "geojson"),  # neighbouring GeoJSON input
    ]
    for meta_oid, attr_oid, fmt in oid_variants:
        metadata = {
            "type": "Feature Layer",
            "name": "Synthetic Roadworks",
            "objectIdField": meta_oid,
            "geometryType": "esriGeometryPoint",
            "maxRecordCount": 100,
            "fields": [
                {"name": meta_oid, "type": "esriFieldTypeOID"},
                {"name": "Status", "type": "esriFieldTypeString"},
            ],
        }

        def fake_query_fetch(url, params=None, **kwargs):
            if params is None:
                return metadata
            if params.get("returnIdsOnly"):
                return {"objectIdFieldName": meta_oid, "objectIds": [20, 10]}
            if fmt == "geojson":
                return {
                    "type": "FeatureCollection",
                    "features": [
                        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [174.76, -36.85]}, "properties": {attr_oid: 20, "Status": "Active"}},
                        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [174.77, -36.86]}, "properties": {attr_oid: 10, "Status": "Planned"}},
                    ],
                }
            return {
                "features": [
                    {"attributes": {attr_oid: 20, "Status": "Active"}},
                    {"attributes": {attr_oid: 10, "Status": "Planned"}},
                ]
            }

        out = io.StringIO()
        with patch.object(cli, "fetch", fake_query_fetch), contextlib.redirect_stdout(out):
            code = cli.main(["query", at_layer, "--fields", "Status", "--limit", "2", "--format", fmt, "--json"])
        assert code == 0, (meta_oid, attr_oid, fmt, code, out.getvalue())
        payload = json.loads(out.getvalue())
        assert payload["feature_count"] == 2 and payload["ordering"] == "object_id"
        assert payload["missing_object_ids_count"] == 0 and not payload["incomplete"] and not payload["truncated"]
        if fmt == "geojson":
            returned_ids = [f["properties"][attr_oid] for f in payload["features"]]
            assert returned_ids == [10, 20], returned_ids
        elif fmt == "json":
            returned_ids = [f["attributes"][attr_oid] for f in payload["results"]]
            assert returned_ids == [10, 20], returned_ids
        else:
            csv_text = payload["results"][0]["csv"]
            assert "10,Planned" in csv_text and "20,Active" in csv_text, csv_text

    # Negative check: truly missing or non-int OID still raises exit 6 paging_failure
    bad_metadata = {
        "type": "Feature Layer",
        "name": "Synthetic Roadworks",
        "objectIdField": "OBJECTID",
        "geometryType": "esriGeometryPoint",
        "maxRecordCount": 100,
        "fields": [{"name": "OBJECTID", "type": "esriFieldTypeOID"}],
    }
    for bad_attrs in [{"Status": "Active"}, {"objectid": "not-an-int"}, {"objectid": True}]:
        def bad_oid_fetch(url, params=None, **kwargs):
            if params is None:
                return bad_metadata
            if params.get("returnIdsOnly"):
                return {"objectIdFieldName": "OBJECTID", "objectIds": [10]}
            return {"features": [{"attributes": bad_attrs}]}

        out = io.StringIO()
        with patch.object(cli, "fetch", bad_oid_fetch), contextlib.redirect_stdout(out):
            code = cli.main(["query", at_layer, "--format", "json", "--json"])
        payload = json.loads(out.getvalue())
        assert code == 6 and payload["error"]["reason"] == "paging_failure", (bad_attrs, code, payload)

    print("[PASS] regression case-insensitive OID lookup on json/csv/geojson and missing-OID rejection")

    # 4. Non-finite number handling / strict JSON (allow_nan=False)
    for bad_json in (b'{"count": NaN}', b'{"count": Infinity}', b'{"count": -Infinity}'):
        with patch.object(cli.urllib.request, "build_opener") as opener:
            opener.return_value.open.return_value = io.BytesIO(bad_json)
            try:
                cli.fetch(at_layer)
            except cli.ClientError as exc:
                assert exc.code == 6 and exc.category == "malformed_response", (bad_json, exc.code, exc.category)
            else:
                raise AssertionError(f"non-finite JSON accepted: {bad_json!r}")

    out = io.StringIO()
    with (
        patch.object(cli, "execute", return_value={"meta": cli.provenance(at_layer, "at"), "results": [{"value": float("nan")}]}),
        contextlib.redirect_stdout(out),
    ):
        code = cli.main(["count", at_layer, "--json"])
    assert code == 6, (code, out.getvalue())
    strict_err = json.loads(out.getvalue(), parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)))
    assert strict_err["results"] == [] and strict_err["error"]["code"] == 6
    print("[PASS] regression strict finite JSON parsing and allow_nan=False output")


if __name__ == "__main__":
    result = run_contract_test(Path(__file__).resolve().parents[1])
    if result == 0:
        from fixture_checks import run
        run()
        run_regression_checks()
        from lookup_checks import run as run_lookups
        run_lookups()
    raise SystemExit(result)
