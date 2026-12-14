#!/usr/bin/env python3
"""Deterministic spatial checks using a captured public CAS response."""
import contextlib
import copy
import importlib.util
import io
import json
from pathlib import Path
from unittest.mock import patch


def run_spatial_tests():
    root = Path(__file__).resolve().parents[1]
    fixture = json.loads((root / "tests/fixtures/spatial.json").read_text())
    spec = importlib.util.spec_from_file_location("cas_spatial_cli", root / "scripts/cli.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    calls = []

    def request(url, params=None, **kwargs):
        calls.append((url, copy.deepcopy(params)))
        if url == module.ARCGIS_LAYER:
            return copy.deepcopy(fixture["metadata"])
        if params.get("returnCountOnly") == "true":
            return copy.deepcopy(fixture["count"])
        response = copy.deepcopy(fixture["response"])
        offset, size = int(params["resultOffset"]), int(params["resultRecordCount"])
        response["features"] = response["features"][offset:offset + size]
        return response

    def run(argv, expect=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                module.main(argv)
                code = 0
            except SystemExit as exc:
                code = exc.code
        assert code == expect, (argv, code, err.getvalue())
        assert "Traceback" not in err.getvalue()
        return json.loads(out.getvalue()) if code == 0 else err.getvalue()

    common = ["crashes", "--from", "2025-01-01", "--to", "2025-12-31", "--limit", "3", "--json"]
    with patch.object(module, "request_json", request), patch.object(module, "PAGE_SIZE", 2):
        data = run(common + ["--bbox", fixture["bbox"], "--format", "geojson"])
        assert data["type"] == "FeatureCollection" and len(data["features"]) == 3
        assert data["total_matching"] == fixture["count"]["count"]
        first = data["features"][0]
        assert first["id"] == fixture["response"]["features"][0]["attributes"]["OBJECTID"]
        assert first["geometry"]["coordinates"] == [fixture["response"]["features"][0]["geometry"]["x"], fixture["response"]["features"][0]["geometry"]["y"]]
        assert first["properties"]["publisher"] == data["publisher"]
        assert data["licence"] == "CC BY 4.0" and data["retrieved_at"].endswith("Z") and data["latest_data"].endswith("Z")
        query_calls = [params for url, params in calls if url == module.ARCGIS_QUERY]
        assert len(query_calls) == 3
        assert all(p["geometryType"] == "esriGeometryEnvelope" and p["inSR"] == "4326" for p in query_calls)
        assert [p["resultOffset"] for p in query_calls if "resultOffset" in p] == ["0", "2"]
        print("[PASS] fixture CAS bbox count, paging, WGS84 GeoJSON and provenance")

        calls.clear()
        nearby = run(common + ["--near", "174.740,-36.890", "--radius", "500"])
        assert nearby["records"] and nearby["spatial_filter"]["distance"] == 500
        assert all(p["units"] == "esriSRUnit_Meter" for u, p in calls if u == module.ARCGIS_QUERY)
        legacy = run(common + ["--source", "arcgis"])
        assert legacy["kind"] == "crashes" and legacy["records"][0]["object_id"] == first["id"]
        assert "spatial_filter" not in legacy and "geometry" not in legacy["records"][0]
        print("[PASS] fixture CAS server distance filter and legacy record envelope")

        for args in (["--bbox", "174,-36,173,-35"], ["--bbox", "nan,-36,175,-35"],
                     ["--radius", "500"], ["--near", "174,-36", "--radius", "inf"],
                     ["--bbox", fixture["bbox"], "--source", "csv"]):
            run(common + args, 2)
        print("[PASS] contract CAS spatial validation fails cleanly")

    def unavailable(*args, **kwargs):
        raise module.DataError("network error: unavailable")

    with patch.object(module, "arcgis_query", unavailable), patch.object(module, "request_csv_rows", side_effect=AssertionError("spatial CSV fallback")):
        assert "network error" in run(common + ["--bbox", fixture["bbox"]], 1)
    print("[PASS] contract CAS spatial outages cannot return unfiltered CSV results")

    # Regression 1: csv_crashes must return exact total_matching when NOT capped, and None when capped
    sample_rows = [
        {"OBJECTID": "1", "crashYear": "2025", "crashSeverity": "Fatal Crash", "region": "Auckland", "tlaName": "Auckland"},
        {"OBJECTID": "2", "crashYear": "2025", "crashSeverity": "Fatal Crash", "region": "Auckland", "tlaName": "Auckland"},
        {"OBJECTID": "3", "crashYear": "2025", "crashSeverity": "Fatal Crash", "region": "Auckland", "tlaName": "Auckland"},
    ]
    csv_args = module.build_parser().parse_args(["crashes", "--source", "csv", "--from", "2025-01-01", "--to", "2025-12-31", "--limit", "2", "--json"])
    with patch.object(module, "request_csv_rows", return_value=(sample_rows, False)):
        total, recs, _notes = module.csv_crashes(csv_args, 2025, 2025, 2)
        assert total == 3 and len(recs) == 2, f"uncapped csv_crashes returned total={total!r}, len={len(recs)}"
    with patch.object(module, "request_csv_rows", return_value=(sample_rows, True)):
        total, recs, _notes = module.csv_crashes(csv_args, 2025, 2025, 2)
        assert total is None and len(recs) == 2, f"capped csv_crashes should return total=None, got {total!r}"

    # Regression 2: GeoJSON coordinates must reject NaN/Inf/half-null/out-of-bounds and map {x: None, y: None} to geometry=None
    null_geom_resp = {
        "features": [
            {"attributes": {"OBJECTID": 10, "crashYear": 2025, "crashSeverity": "Minor Crash"}, "geometry": {"x": None, "y": None}}
        ]
    }
    with patch.object(module, "crash_count", return_value=1), patch.object(module, "arcgis_query", return_value=null_geom_resp):
        _t, recs = module.paged_crashes("1=1", 5, geometry=True)
        assert recs[0]["geometry"] is None, f"null x/y geometry produced invalid Point: {recs[0]['geometry']!r}"

    for bad_geom in ({"x": float("nan"), "y": -36.8}, {"x": 174.7, "y": None}, {"x": 200.0, "y": -36.8}, {"x": True, "y": -36.8}):
        bad_resp = {"features": [{"attributes": {"OBJECTID": 11, "crashYear": 2025}, "geometry": bad_geom}]}
        with patch.object(module, "crash_count", return_value=1), patch.object(module, "arcgis_query", return_value=bad_resp):
            try:
                module.paged_crashes("1=1", 5, geometry=True)
                raise AssertionError(f"invalid GeoJSON geometry accepted: {bad_geom!r}")
            except module.DataError:
                pass

    # Regression 3: request_csv_rows streams incrementally without reading the whole CSV past scan_cap
    class StreamingCSVResponse:
        def __init__(self):
            self.reads = 0
            self._lines = [
                b"OBJECTID,crashYear,crashSeverity\n",
                b"1,2025,Fatal Crash\n",
                b"2,2025,Fatal Crash\n",
                b"3,2025,Fatal Crash\n",
                b"4,2025,Fatal Crash\n",
            ]
            self._idx = 0
            self.headers = {}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def geturl(self):
            return module.CSV_URL

        def readline(self, size=-1):
            self.reads += 1
            if self._idx >= len(self._lines):
                return b""
            line = self._lines[self._idx]
            self._idx += 1
            return line

        def read(self, size=-1):
            if size == -1 or size is None:
                raise AssertionError("request_csv_rows buffered the entire CSV instead of streaming")
            return self.readline(size)

    stream_resp = StreamingCSVResponse()

    class StreamingOpener:
        def open(self, req, timeout=None):
            return stream_resp

    with patch.object(module.urllib.request, "build_opener", return_value=StreamingOpener()):
        rows, capped = module.request_csv_rows(2)
        assert len(rows) == 2 and capped is True and stream_resp._idx < len(stream_resp._lines), (
            f"request_csv_rows did not stream-stop at scan_cap: rows={len(rows)} capped={capped} idx={stream_resp._idx}"
        )
    print("[PASS] regression csv_crashes total_matching, streaming CSV cap, and GeoJSON coordinate validation")


if __name__ == "__main__":
    run_spatial_tests()
