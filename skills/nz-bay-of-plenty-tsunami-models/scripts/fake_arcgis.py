#!/usr/bin/env python3
"""Offline stand-in for the map service, used by test_contract.py."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import arcgis

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def fixture(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class Service:
    """Answers layer, count and page requests from recorded layers.

    ``layers`` maps the end of a layer URL to {"layer": description, "features": [...]}.
    ``select`` may narrow features the way the real service would, given the query arguments.
    """

    def __init__(self, layers: dict, select=None):
        self.layers = deepcopy(layers)
        self.select = select or (lambda path, features, query: features)
        self.calls: list = []
        self.override = None
        self.cap = None

    def fetch_json(self, url, **options):
        assert options["allowed_hosts"] == (arcgis.HOST,) and options["timeout"]
        parts = urlsplit(url)
        assert parts.hostname == arcgis.HOST and parts.scheme == "https"
        query = {key: values[0] for key, values in parse_qs(parts.query).items()}
        self.calls.append((parts.path, query))
        if self.override is not None:
            reply = self.override(parts.path, query)
            if isinstance(reply, Exception):
                raise reply
            if reply is not None:
                return reply
        path = parts.path.removesuffix("/query")
        name = next(key for key in self.layers if path.endswith(key))
        if not parts.path.endswith("/query"):
            return deepcopy(self.layers[name]["layer"])
        features = self.select(name, self.layers[name]["features"], query)
        if query.get("returnCountOnly") == "true":
            return {"count": len(features)}
        start = int(query.get("resultOffset", 0))
        size = int(query["resultRecordCount"])
        if self.cap:
            size = min(size, self.cap)
        page = deepcopy(features[start:start + size])
        if query["returnGeometry"] == "false":
            for feature in page:
                feature.pop("geometry", None)
        reply = {"features": page}
        if start + size < len(features):
            reply["exceededTransferLimit"] = True
        return reply


def invoke(main, service: Service, *args, json_output=True):
    """Run a command against the stand-in and return its exit code and output."""
    out, err = io.StringIO(), io.StringIO()
    argv = [*args, "--json"] if json_output else list(args)
    with patch.object(arcgis.nzfetch, "fetch_json", side_effect=service.fetch_json), \
            redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    if not json_output:
        return code, out.getvalue() + err.getvalue()
    assert not err.getvalue(), err.getvalue()
    data = json.loads(out.getvalue())
    assert "status" not in data
    meta = data["meta"]
    assert meta["source_url"].startswith("https://") and meta["publisher"] and meta["licence"]
    assert meta["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code, data
    else:
        assert "error" not in data
        assert meta["latest_data"] and meta["latest_data_meaning"] and isinstance(meta["warnings"], list)
    return code, data


def check_failures(main, service: Service, *args) -> None:
    """The same failures must never look like an answer, whichever command meets them."""
    def fails(reply, code, kind):
        service.override = lambda path, query: reply
        got, data = invoke(main, service, *args)
        assert got == code and data["error"]["type"] == kind, (reply, got, data)
        assert invoke(main, service, *args, json_output=False)[0] == code
        service.override = None
        return data["error"]

    net = arcgis.nzfetch
    fails(net.Blocked("HTTP 403"), 4, "blocked")
    assert fails(net.RateLimited("HTTP 429", retry_after="30"), 4, "blocked")["retry_after"] == "30"
    fails(net.FetchError("timed out"), 5, "upstream_unavailable")
    fails(net.UnexpectedReply("HTTP 404"), 6, "schema_failure")
    fails({"error": {"code": 400, "message": "Invalid URL"}}, 6, "schema_failure")
    fails({"error": {"code": 503, "message": "busy"}}, 5, "upstream_unavailable")
    fails({"error": {"code": 499, "message": "Token Required"}}, 4, "blocked")
    fails([], 6, "schema_failure")
    fails({}, 6, "schema_failure")

    def no_list(path, query):
        return {"count": 1} if path.endswith("/query") else None

    service.override = no_list
    assert invoke(main, service, *args)[0] == 6
    service.override = None
    # A renamed field must be an error, not a column of blanks.
    for name in service.layers:
        fields = service.layers[name]["layer"]["fields"]
        kept = list(fields)
        fields.clear()
        service.layers[name]["layer"]["fields"] = []
        assert invoke(main, service, *args)[0] in (0, 6)
        service.layers[name]["layer"]["fields"] = kept
    broken = type(service)(service.layers, service.select)
    for name in broken.layers:
        broken.layers[name]["layer"]["fields"] = []
    assert invoke(main, broken, *args)[0] == 6
