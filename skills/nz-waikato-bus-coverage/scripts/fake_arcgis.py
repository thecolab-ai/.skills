"""An offline stand-in for the map service, so tests check the queries as well as the parsing."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import re
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import arcgis

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def like(pattern):
    return re.compile("".join(".*" if c == "%" else "." if c == "_" else re.escape(c) for c in pattern), re.I | re.S)


def passes(where, row):
    """Evaluate the small set of filters these skills send. Anything else is a test failure."""
    for clause in re.split(r" AND ", where):
        if clause == "1=1":
            continue
        match = re.fullmatch(r"(\w+)\s*(LIKE|=|<>|IN)\s*(.+)", clause, re.S)
        assert match, f"unsupported filter {clause!r}"
        field, sign, rest = match.groups()
        assert field in row, f"filter on a field the layer does not have: {field}"
        value = row[field]
        wanted = [quoted.replace("''", "'") if quoted or not plain else int(plain)
                  for quoted, plain in re.findall(r"'((?:[^']|'')*)'|(-?\d+)", rest)]
        if sign == "LIKE":
            good = value is not None and bool(like(wanted[0]).fullmatch(value))
        elif sign == "<>":
            good = value is not None and value != wanted[0]
        else:
            good = value in wanted
        if not good:
            return False
    return True


class Service:
    """Answers like ArcGIS for the layers it holds. `change` lets a test break one reply."""

    def __init__(self, layers, change=None, page=2):
        self.layers, self.change, self.page, self.calls = deepcopy(layers), change, page, []

    def __call__(self, url, **options):
        parts = urlsplit(url)
        assert parts.hostname in options["allowed_hosts"] and options["timeout"] <= 30 and options["same_page"]
        params = {key: value[0] for key, value in parse_qs(parts.query, keep_blank_values=True).items()}
        self.calls.append((parts.path, params))
        found = self.answer(parts.path, params)
        return self.change(parts.path, params, found) if self.change else found

    def answer(self, path, params):
        base, query = (path[:-6], True) if path.endswith("/query") else (path, False)
        name = next((key for key in self.layers if base.endswith(key)), None)
        assert name, f"unexpected address {path}"
        layer = self.layers[name]
        if not query:
            return layer["info"]
        rows = [f for f in layer["features"] if passes(params["where"], f["attributes"])]
        if "geometry" in params:
            assert params["inSR"] == "4326" and params["spatialRel"] == "esriSpatialRelIntersects"
            # A line fixture carries no shape. `in_area` says whether the live service matched it.
            rows = [f for f in rows if f.get("in_area", True)]
            if params["geometryType"] == "esriGeometryPoint" and "distance" in params:
                assert params["units"] == "esriSRUnit_Meter"
                lon, lat = map(float, params["geometry"].split(","))
                rows = [f for f in rows if "x" not in (f.get("geometry") or {})
                        or arcgis.distance_km((lat, lon), f["geometry"]["x"], f["geometry"]["y"]) * 1000 <= float(params["distance"])]
            if params["geometryType"] == "esriGeometryEnvelope" and "x" in (layer["features"][0].get("geometry") or {}):
                w, s, e, n = map(float, params["geometry"].split(","))
                rows = [f for f in rows if type((f.get("geometry") or {}).get("x")) not in (int, float)
                        or w <= f["geometry"]["x"] <= e and s <= f["geometry"]["y"] <= n]
        if params.get("returnCountOnly") == "true":
            return {"count": len(rows)}
        if params.get("returnIdsOnly") == "true":
            # Only asked with a bare point here. `covers` says whether the live shape contains it.
            return {"objectIdFieldName": "FID", "objectIds": [f["attributes"]["FID"] for f in rows if f.get("covers")] or None}
        if "outStatistics" in params:
            field = json.loads(params["outStatistics"])[0]["onStatisticField"]
            stamps = [f["attributes"][field] for f in rows if type(f["attributes"][field]) is int]
            return {"features": [{"attributes": {"newest": max(stamps, default=None)}}]}
        wanted = params["outFields"].split(",")
        if params.get("returnDistinctValues") == "true":
            values = sorted({f["attributes"][wanted[0]] for f in rows if f["attributes"][wanted[0]] is not None})
            return {"features": [{"attributes": {wanted[0]: value}} for value in values]}
        assert params["orderByFields"] and params["outSR"] == "4326"
        start = int(params["resultOffset"])
        size = min(self.page, int(params["resultRecordCount"]))
        batch = [{"attributes": {k: f["attributes"][k] for k in wanted if k in f["attributes"]},
                  **({"geometry": f.get("geometry")} if params["returnGeometry"] == "true" else {})} for f in rows[start:start + size]]
        return {"features": batch, "exceededTransferLimit": start + size < len(rows)}


def run(cli, args, service, code=0):
    """Run the CLI on the stand-in, in both output modes, and return the JSON answer."""
    results = []
    for extra in ([], ["--json"]):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(cli.runner.nzfetch, "fetch_json", side_effect=service), redirect_stdout(out), redirect_stderr(err):
            got = cli.main([*args, *extra])
        assert got == code, (args, got, out.getvalue()[:600], err.getvalue()[:600])
        results.append((out.getvalue(), err.getvalue()))
    text, errors = results[0]
    data = json.loads(results[1][0])
    assert "status" not in data and data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
        assert "--format" in args or errors.strip(), "a text failure must explain itself"
    elif "--format" not in args:
        assert "source url:" in text and "retrieved at:" in text, text[-500:]
    return data


def failures(cli, args, layers):
    """Outages, refusals and changed replies must each be an error with its own code."""
    def broken(exc):
        def raise_it(*_):
            raise exc
        return raise_it
    net = cli.runner.nzfetch
    limited = run(cli, args, Service(layers, broken(net.RateLimited("HTTP 429", retry_after="120"))), 4)
    assert limited["error"]["retry_after"] == "120"
    run(cli, args, Service(layers, broken(net.Blocked("HTTP 403"))), 4)
    run(cli, args, Service(layers, broken(net.FetchError("timed out"))), 5)
    run(cli, args, Service(layers, lambda *_: {"error": {"code": 429, "message": "slow down"}}), 4)
    run(cli, args, Service(layers, lambda *_: {"error": {"code": 500, "message": "down"}}), 5)
    run(cli, args, Service(layers, lambda *_: {"error": {"code": 400, "message": "Invalid URL"}}), 6)
    run(cli, args, Service(layers, lambda *_: {}), 6)
    run(cli, args, Service(layers, lambda *_: []), 6)
    moved = deepcopy(layers)
    for layer in moved.values():
        layer["info"]["serviceItemId"] = "0" * 32
    run(cli, args, Service(moved), 6)
    lost = deepcopy(layers)
    for layer in lost.values():
        layer["info"]["fields"] = layer["info"]["fields"][:1]
    run(cli, args, Service(lost), 6)

    def short(path, params, reply):
        return dict(reply, features=[]) if params.get("resultOffset", "0") != "0" else reply
    return short
