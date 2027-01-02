#!/usr/bin/env python3
"""A stand-in ArcGIS source and the checks every lookup in this skill must pass, with no network."""
from __future__ import annotations

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from typing import Any, Callable
from unittest.mock import patch

import arcgis
import nzfetch

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
NO_FILTER: Callable[[dict, str], bool] = lambda values, where: True


def load(*names: str) -> dict[str, dict[str, Any]]:
    """Trimmed real replies, by layer URL."""
    layers = [json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8")) for name in names]
    return {layer["url"]: layer for layer in layers}


class Source:
    """Answers metadata, count, distinct-value and record requests from saved replies."""

    def __init__(self, layers: dict[str, dict[str, Any]], keep: Callable[[dict, str], bool] = NO_FILTER, extra: int = 0,
                 fail: dict[str, Exception] | None = None):
        self.layers, self.keep, self.extra, self.fail = deepcopy(layers), keep, extra, fail or {}
        self.asked: list[dict[str, Any]] = []

    def __call__(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        self.asked.append({"url": url, **params})
        base = url.removesuffix("/query")
        for part, exc in self.fail.items():
            if part in base:
                raise exc
        layer = self.layers[base]
        if url == base:
            return layer["metadata"]
        if "objectIds" in params:
            wanted = {int(i) for i in params["objectIds"].split(",")}
            found = [f for f in layer["features"] if f["attributes"][layer["oid"]] in wanted]
            params = {**params, "resultOffset": 0, "resultRecordCount": len(found)}
        else:
            found = [f for f in layer["features"] if self.keep(f["attributes"], params["where"])]
        if params.get("returnIdsOnly"):
            return {"objectIds": [f["attributes"][layer["oid"]] for f in found] or None}
        if params.get("returnCountOnly"):
            return {"count": len(found) + self.extra}
        names = params["outFields"].split(",")
        if params.get("returnDistinctValues"):
            values = sorted({f["attributes"][names[0]] for f in found if f["attributes"].get(names[0]) is not None})
            return {"features": [{"attributes": {names[0]: v}} for v in values]}
        start = params["resultOffset"]
        page = found[start:start + params["resultRecordCount"]]
        key = "properties" if params["f"] == "geojson" else "attributes"
        out = []
        for f in page:
            row: dict[str, Any] = {key: {n: f["attributes"].get(n) for n in names}}
            if params["returnGeometry"] == "true":
                row["geometry"] = as_geojson(f.get("geometry")) if key == "properties" else f.get("geometry")
            out.append(row)
        return {"features": out, "exceededTransferLimit": start + len(page) < len(found)}


def as_geojson(g: Any) -> Any:
    if not isinstance(g, dict):
        return None
    if "x" in g:
        return {"type": "Point", "coordinates": [g["x"], g["y"]]}
    if "points" in g:
        return {"type": "MultiPoint", "coordinates": g["points"]}
    kind = "paths" if "paths" in g else "rings"
    return {"type": "MultiLineString" if kind == "paths" else "Polygon", "coordinates": g[kind]}


def ask(main: Callable, argv: list[str], source: Any) -> tuple[int, Any]:
    """The exit code and parsed JSON, or the exit code and text."""
    out, err = io.StringIO(), io.StringIO()
    with patch.object(arcgis, "fetch", side_effect=source), redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    machine = "--json" in argv or any(a.startswith("--format") for a in argv)
    if machine:
        assert not err.getvalue(), err.getvalue()
        return code, json.loads(out.getvalue())
    return code, out.getvalue() + err.getvalue()


def standard(main: Callable, argv: list[str], names: list[str], *, paged: bool = True, geojson: bool = True,
             keep: Callable[[dict, str], bool] = NO_FILTER, stale: bool = True, target: str | None = None) -> None:
    """The faults every lookup must survive. `target` is the fixture whose records are damaged, `stale` whether
    the layer has a known update gap to be measured against."""
    layers = load(*names)
    url = json.loads((FIXTURES / f"{target or names[0]}.json").read_text(encoding="utf-8"))["url"]
    question = [*argv, "--json"]

    code, data = ask(main, question, Source(layers, keep))
    assert code == 0 and data["results"], data
    assert set(data) == {"meta", "results"} and data["meta"]["retrieved_at"].endswith("Z")
    assert data["meta"]["source_url"].startswith("https://") and data["meta"]["publisher"] and data["meta"]["licence"]
    for row in data["results"] if "sources" in data["meta"] else ():
        source = next(item for item in data["meta"]["sources"] if item["source"] == row["source"])
        assert row["source_url"] == source["source_url"] and row["publisher"] == source["publisher"]
        assert row["retrieved_at"] == data["meta"]["retrieved_at"] and row["licence"] == source["licence"]
    bad, failure = ask(main, [*argv, "--bad-option", "--json"], Source(layers, keep))
    assert bad == 2 and failure["meta"]["licence"] == data["meta"]["licence"]
    usual = len(data["results"])
    code, text = ask(main, argv, Source(layers, keep))
    assert code == 0 and "Source: " in text and "Retrieved " in text, text
    if geojson:
        code, shapes = ask(main, [*argv, "--format", "geojson"], Source(layers, keep))
        assert code == 0 and shapes["type"] == "FeatureCollection" and len(shapes["features"]) == usual
        assert all(f["geometry"] for f in shapes["features"]) and shapes["meta"]["licence"]

    # Nothing there is an answer, not an error.
    empty = deepcopy(layers)
    for layer in empty.values():
        layer["features"] = []
    for flags in (["--json"], []):
        code, data = ask(main, [*argv, *flags], Source(empty, keep))
        assert code == 0, data
        if flags:
            assert data["results"] == [] and data["meta"]["notes"] and data["meta"]["partial"] is False

    # One odd record does not hide the others, and is named. Nothing readable at all is an error.
    if usual > 1:
        odd = deepcopy(layers)
        first = next(f for f in odd[url]["features"] if keep(f["attributes"], ""))
        oid = first["attributes"][odd[url]["oid"]]
        source = Source(odd, keep)

        def one_bad(asked_url: str, params: dict[str, Any]) -> dict[str, Any]:
            reply = source(asked_url, params)
            for f in reply.get("features", []) if ("resultOffset" in params or "objectIds" in params) and asked_url.startswith(url) else []:
                values = f.get("attributes") or f.get("properties")
                if values.get(odd[url]["oid"]) == oid:
                    values.update({k: None for k in values if k != odd[url]["oid"]})
            return reply

        code, data = ask(main, question, one_bad)
        assert code == 0 and data["results"] and data["meta"]["partial"] is True, data
        assert data["meta"]["skipped_count"] == 1 and any("could not be read" in n for n in data["meta"]["notes"]), data["meta"]

    if len(layers) == 1:
        def all_bad(asked_url: str, params: dict[str, Any]) -> dict[str, Any]:
            reply = Source(layers, keep)(asked_url, params)
            return {"features": [None] * len(reply["features"])} if "resultOffset" in params or "objectIds" in params else reply

        code, data = ask(main, question, all_bad)
        assert code == 6 and data["results"] == [] and data["error"]["type"] == "schema_failure", data
        # The source counts a record that it does not send.
        code, data = ask(main, question, Source(layers, keep, extra=1))
        assert code == 0 and data["meta"]["partial"] is True and "more record(s) than it sent" in " ".join(data["meta"]["notes"])
        # A field this skill needs is gone.
        lost = deepcopy(layers)
        lost[url]["metadata"]["fields"] = lost[url]["metadata"]["fields"][:1]
        code, data = ask(main, question, Source(lost, keep))
        assert code == 6 and "no longer publishes" in data["error"]["message"], data
        for exc, expected in ((nzfetch.RateLimited("HTTP 429", retry_after="30"), 4), (nzfetch.Blocked("bot wall"), 4),
                              (nzfetch.FetchError("timed out"), 5), (arcgis.SourceChanged("not JSON"), 6)):
            code, data = ask(main, question, Source(layers, keep, fail={"": exc}))
            assert code == expected == data["error"]["code"] and data["results"] == [], data
            if expected == 4 and exc.retry_after:
                assert data["error"]["retry_after"] == "30"
        code, text = ask(main, argv, Source(layers, keep, fail={"": nzfetch.FetchError("timed out")}))
        assert code == 5 and text.startswith("error: ") and "timed out" in text, text

    stamped = [layer["metadata"] for layer in layers.values() if layer["metadata"].get("editingInfo")]
    if stamped and len(layers) == 1:
        old = deepcopy(layers)
        old[url]["metadata"]["editingInfo"] = {"dataLastEditDate": 1000000000000}
        code, data = ask(main, question, Source(old, keep))
        assert code == 0 and data["meta"]["latest_data"].startswith("2001-09-09"), data["meta"]
        assert stale == any("Possibly out of date" in n for n in data["meta"]["notes"]), data["meta"]["notes"]

    if paged and usual > 1:
        code, first = ask(main, [*question, "--limit", "1"], Source(layers, keep))
        assert code == 0 and first["meta"]["partial"] is True and first["meta"]["next_offset"] == 1, first["meta"]
        code, second = ask(main, [*question, "--limit", "1", "--offset", "1"], Source(layers, keep))
        assert code == 0 and second["results"][0] != first["results"][0]
        code, data = ask(main, [*question, "--offset", "99999"], Source(layers, keep))
        assert code == 2 and "past the last" in data["error"]["message"]
        assert ask(main, [*question, "--limit", "0"], Source(layers, keep))[0] == 2

    if len(layers) > 1:
        dated = deepcopy(layers)
        for layer in dated.values():
            layer["metadata"]["editingInfo"] = {"dataLastEditDate": 1000000000000}
        newest = list(dated.values())[-1]
        newest["metadata"]["editingInfo"]["dataLastEditDate"] = 1500000000000
        newest["features"] = []
        code, data = ask(main, question, Source(dated, keep))
        assert code == 0 and data["results"] and data["meta"]["latest_data"].startswith("2001")

    if len(layers) > 1:  # one source down is a partial answer that names it; all down is an error
        part = url.rsplit("/services/", 1)[-1]
        code, data = ask(main, question, Source(layers, keep, fail={part: nzfetch.Blocked("bot wall")}))
        assert code == 0 and data["meta"]["partial"] is True and any(s.get("failed") for s in data["meta"]["sources"]), data["meta"]
        assert any("could not be read" in n for n in data["meta"]["notes"])
        code, data = ask(main, question, Source(layers, keep, fail={"": nzfetch.RateLimited("HTTP 429", retry_after="30")}))
        assert code == 4 and data["error"]["retry_after"] == "30" and data["results"] == []

    code, data = ask(main, [*question, "--no-such-option"], Source(layers, keep))
    assert code == 2 and data["error"]["type"] == "invalid_input"


def live(main: Callable, questions: list[tuple[str, list[str]]]) -> int:
    """Ask the real source. An outage or a block is a skip that names its cause; anything else unexpected fails."""
    failed = 0
    for name, argv in questions:
        out = io.StringIO()
        with redirect_stdout(out):
            code = main([*argv, "--json"])
        data = json.loads(out.getvalue())
        if code in (4, 5):
            print(f"[SKIP] live {name}: {data['error']['message']}")
        elif code or not data["results"] or data["meta"]["skipped_count"]:
            print(f"[FAIL] live {name}: {data.get('error') or data['meta']}")
            failed = 1
        else:
            print(f"[PASS] live {name}: {len(data['results'])} of {data['meta']['total_matches']} records")
    return failed


def transport() -> None:
    """What comes back over the wire, below the stand-in source."""
    url = "https://example.invalid/FeatureServer/0/query"
    cases = ((b'{"count": 0}', None), (b'{"error": {"code": 400, "message": "Invalid field"}}', arcgis.SourceChanged),
             (b'{"error": {"code": 499, "message": "Token Required"}}', nzfetch.Blocked),
             (b'{"error": {"code": 504, "message": "Timeout"}}', nzfetch.FetchError), (b"<html>", arcgis.SourceChanged),
             (b"[]", arcgis.SourceChanged))
    for body, expected in cases:
        with patch.object(nzfetch, "fetch_bytes", return_value=(body, "application/json", url)):
            try:
                assert arcgis.fetch(url, {"f": "json"}) == {"count": 0} and expected is None
            except (ValueError, nzfetch.FetchError) as exc:
                assert expected and type(exc) is expected, (body, exc)
    # A question too long for an address is sent as a form.
    for size, sent in ((10, False), (3000, True)):
        with patch.object(nzfetch, "fetch_bytes", return_value=(b"{}", "application/json", url)) as wire:
            arcgis.fetch(url, {"where": "x" * size})
        assert ("data" in wire.call_args.kwargs) is sent and len(wire.call_args.args[0]) < arcgis.LONG_URL
    with patch.object(nzfetch, "fetch_bytes", side_effect=nzfetch.WrongPage("moved")):
        try:
            arcgis.fetch(url, {})
            raise AssertionError("a redirect was read as an answer")
        except arcgis.SourceChanged:
            pass


def ids_only() -> None:
    """A server with unreliable pages is asked for its ids first, and a record it then leaves out is counted."""
    layer = arcgis.Layer("x", "Test layer", "https://example.invalid/0", "P", "L", "point", ("A",), by_ids=True)
    records = [{"attributes": {"OBJECTID": i, "A": f"r{i}"}, "geometry": {"x": 175.0, "y": -37.0}} for i in (5, 3, 9, 7)]
    fields = [{"name": "OBJECTID"}, {"name": "A"}]
    source = Source({layer.url: {"url": layer.url, "oid": "OBJECTID", "features": records,
                                 "metadata": {"fields": fields, "geometryType": "esriGeometryPoint"}}})
    parse = lambda record: {"id": record.oid, "a": record.need("A")}
    with patch.object(arcgis, "fetch", side_effect=source):
        info = arcgis.describe(layer)
        first = arcgis.select(info, parse, limit=3)
        rest = arcgis.select(info, parse, limit=3, offset=3)
    assert [r["id"] for r in first.rows] == [5, 3, 7] and first.next_offset == 3 and [r["id"] for r in rest.rows] == [9]
    assert not any("resultOffset" in q for q in source.asked)

    def short(url: str, params: dict[str, Any]) -> dict[str, Any]:
        reply = source(url, params)
        return {"features": reply["features"][:-1]} if "objectIds" in params else reply

    with patch.object(arcgis, "fetch", side_effect=short):
        found = arcgis.select(info, parse)
    assert len(found.rows) == 3 and found.missing == 1 and found.partial
    for bad in ({}, {"objectIds": [1, 1]}, {"objectIds": ["1"]}):
        with patch.object(arcgis, "fetch", return_value=bad):
            try:
                arcgis.record_ids(layer, "1=1", {})
                raise AssertionError(bad)
            except arcgis.SourceChanged:
                pass


def helpers() -> None:
    assert arcgis.moment(1798138878742).isoformat(timespec="seconds") == "2026-12-25T08:01:18+13:00"
    # Midnight UTC and midnight in New Zealand, summer and winter, give the same calendar date.
    for ms in (1792713600000, 1792666800000):
        assert arcgis.moment(ms).date().isoformat() == "2026-10-23", arcgis.moment(ms)
    assert arcgis.moment(1782864000000).utcoffset().total_seconds() == 12 * 3600
    for bad in (True, "x", float("nan"), 1e15, None):
        try:
            arcgis.moment(bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    assert arcgis.latlon("-37.787,175.279") == (-37.787, 175.279) and arcgis.latlon("-43.95,-176.55")
    for bad in ("175.279,-37.787", "-37.787", "a,b", "-33.86,151.2", "nan,175"):
        try:
            arcgis.latlon(bad)
            raise AssertionError(bad)
        except arcgis.argparse.ArgumentTypeError:
            pass
    assert arcgis.join_arguments(["--near", "-37.7,175.2", "--json"]) == ["--near=-37.7,175.2", "--json"]
    assert arcgis.quote("O'Neill") == "'O''Neill'"
    assert arcgis.has_words("ST GEORGES BAY RD", arcgis.road_words("St George\u2019s Bay Road"))
    assert not arcgis.has_words("STATION ROAD", arcgis.road_words("Stat"))
    assert arcgis.one_of("council", "whangarei", ["Whangar\u0113i District", "Waikato District"]) == "Whangar\u0113i District"
    for given in ("Wa", "Atlantis", "%"):
        try:
            arcgis.one_of("council", given, ["Waikato District", "Waipa District"])
            raise AssertionError(given)
        except arcgis.InputError:
            pass


def check_count() -> None:
    layer = arcgis.Layer("x", "Test", "https://example.invalid/0", "P", "L", "point", ("A",), ("B",))
    info = arcgis.Info(layer, None, {}, ("OBJECTID", "A", "B"), [])
    item = {"attributes": {"OBJECTID": 1, "A": "one"}}
    def read(record):
        return {"a": record.need("A"), "b": record.text("B")}

    with patch.object(arcgis, "fetch", side_effect=[{"count": 1}, {"features": [item]}]):
        assert arcgis.select(info, read).rows == [{"a": "one", "b": None}]
    for page in ({"features": [item], "exceededTransferLimit": True}, {"features": [item, item]}):
        with patch.object(arcgis, "fetch", side_effect=[{"count": 1}, page]):
            try:
                arcgis.select(info, read)
                raise AssertionError("a contradictory last page was treated as complete")
            except arcgis.SourceChanged:
                pass


def everywhere() -> None:
    check_count()
    transport()
    ids_only()
    helpers()
