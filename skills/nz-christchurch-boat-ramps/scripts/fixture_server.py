"""Answer the map service's queries from tests/fixtures/layers.json, for tests without a network."""
from __future__ import annotations

import copy
import io
import json
import re
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import gis

SAVED = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/layers.json").read_text(encoding="utf-8"))
NOW = datetime.fromisoformat(SAVED["now"])


def keeps(where: str, attributes: dict) -> bool:
    """Whether a record passes the IN lists of a query. Other conditions are taken as true."""
    def holds(part):
        found = re.fullmatch(r"\(*(\w+) (NOT )?IN \(('.*')\)\)*", part.strip())
        return part != "1=0" and (not found or (attributes.get(found[1]) in found[3][1:-1].replace("''", "'").split("','")) != bool(found[2]))
    return all(any(map(holds, group.split(" OR "))) for group in where.split(" AND "))


class Service:
    """Trimmed real layers. It pages, orders, counts and lists values, and hands the rest to `match`."""

    def __init__(self, match=None, change=None, fail=None, count=None, unsent=0, most=2000):
        self.layers = copy.deepcopy(SAVED["layers"])
        self.asked, self.match, self.fail, self.count, self.unsent, self.most = [], match, fail, count, unsent, most
        if change:
            change(self.layers)

    def __call__(self, url, **options):
        assert options["allowed_hosts"] == {urlsplit(url).hostname} and options["timeout"] and options["same_page"]
        if isinstance(self.fail, Exception):
            raise self.fail
        if self.fail is not None:
            return self.fail
        if "/query?" not in url:  # the layer's own description
            return self.layers[url.split("?")[0]]["about"]
        ask = {k: v[0] for k, v in parse_qs(urlsplit(url).query, keep_blank_values=True).items()}
        self.asked.append(ask)
        layer = self.layers[url.split("/query?")[0]]
        rows = [f for f in layer["features"] if (self.match is None or self.match(ask, f)) and keeps(ask.get("where", ""), f["attributes"])]
        fields = [{"name": n} for n in layer["fields"]]
        if ask.get("returnCountOnly") == "true":
            return {"count": len(rows) if self.count is None else self.count}
        if ask.get("returnIdsOnly") == "true":
            ids = [f["attributes"][layer["key"]] for f in rows]
            return {"objectIds": ids + [9_000_000 + i for i in range(self.unsent)] if ids or self.unsent else None}
        if "objectIds" in ask:
            wanted = set(map(int, ask["objectIds"].split(",")))
            rows = [f for f in rows if f["attributes"][layer["key"]] in wanted]
        if "outStatistics" in ask:
            return layer["statistics"]
        if ask.get("returnDistinctValues") == "true":
            name = ask["outFields"]
            values = sorted({f["attributes"].get(name) for f in rows} - {None}) + layer.get("other_values", {}).get(name, [])
            return {"fields": fields, "features": [{"attributes": {name: v}} for v in values]}
        for term in reversed(ask.get("orderByFields", "").split(",")):
            name, _, way = term.partition(" ")
            rows.sort(key=lambda f: (f["attributes"].get(name) is not None, f["attributes"].get(name) or 0) if name else 0,
                      reverse=way == "DESC")
        start = int(ask.get("resultOffset", 0))
        if "objectIds" not in ask:
            rows = rows[start:start + min(self.most, int(ask.get("resultRecordCount", self.most)))]
        if ask.get("returnGeometry") == "false":
            rows = [{"attributes": f["attributes"]} for f in rows]
        return {"fields": fields, "features": rows} if rows else {"features": []}  # the real service drops the columns too


def ask(cli, arguments, code=0, **service):
    """Run the CLI against the saved layers and return its JSON and the service."""
    server = service.pop("server", None) or Service(**service)
    out = io.StringIO()
    machine = any(a.startswith("--format") for a in arguments)
    with patch.object(gis.nzfetch, "fetch_json", server), patch.object(gis, "utcnow", lambda: NOW), redirect_stdout(out):
        got = cli.main([*arguments, *([] if machine else ["--json"])])
    assert got == code, (arguments, got, out.getvalue()[:2000])
    data = json.loads(out.getvalue())
    assert "status" not in data and data["meta"]["source_url"].startswith("https://")
    assert data["meta"]["publisher"] and data["meta"]["licence"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code and data["error"]["message"], data
    else:
        assert "error" not in data and "_shape" not in out.getvalue(), arguments
    return data, server


def text(cli, arguments, code=0, **service):
    out, err = io.StringIO(), io.StringIO()
    with patch.object(gis.nzfetch, "fetch_json", Service(**service)), patch.object(gis, "utcnow", lambda: NOW), \
            redirect_stdout(out), redirect_stderr(err):
        assert cli.main(arguments) == code, err.getvalue()
    assert not out.getvalue() if code else not err.getvalue()
    return out.getvalue() + err.getvalue()


def common_checks(cli, arguments, url, *, required, spatial=True):
    """What every command must do when the source is empty, odd, short, blocked, down or changed."""
    blocked = gis.nzfetch
    for failure, code in ((blocked.Blocked("HTTP 403"), 4), (blocked.RateLimited("HTTP 429", retry_after="120"), 4),
                          (blocked.FetchError("timed out"), 5), (blocked.UnexpectedReply("HTTP 404"), 6),
                          ({"error": {"code": 400, "message": "Unable to complete operation.", "details": []}}, 6),
                          ({"error": {"code": 499, "message": "Token Required"}}, 4), ({"error": {"code": 500}}, 5),
                          ({}, 6), ([], 6)):
        data, _ = ask(cli, arguments, code, fail=failure)
        if isinstance(failure, blocked.RateLimited):
            assert data["error"]["retry_after"] == "120"
        assert "error:" in text(cli, arguments, code, fail=failure)

    id_column = SAVED["layers"][url]["key"]
    whole, _ = ask(cli, arguments)
    assert whole["results"] and whole["meta"]["partial"] is False and whole["meta"]["skipped_count"] == 0

    def lose_column(layers):
        layers[url]["fields"].remove(required)

    def one_odd(layers):
        layers[url]["features"].append({"attributes": dict(layers[url]["features"][0]["attributes"],
                                                           **{id_column: 999_999_001, required: None})})

    def all_odd(layers):
        for feature in layers[url]["features"]:
            feature["attributes"][required] = None

    ask(cli, arguments, 6, change=lose_column)
    ask(cli, arguments, 6, change=all_odd)
    odd, _ = ask(cli, arguments, change=one_odd)
    assert odd["results"] and odd["meta"]["partial"] and not odd["meta"]["complete"]
    assert odd["meta"]["skipped_count"] == 1 and "999999001" in " ".join(odd["meta"]["warnings"])
    assert "PARTIAL" in text(cli, arguments, change=one_odd)

    def twice(layers):
        layers[url]["features"] *= 2
    double, _ = ask(cli, arguments, change=twice)
    assert double["results"] == whole["results"] and not double["meta"]["partial"] and double["meta"]["repeated_records_merged"] >= len(whole["results"])

    # The server may send fewer than it lists. The rest are asked for by ID, and any still missing are declared.
    if spatial:
        where = ["--lat", "-43.53", "--lon", "172.63"]
        all_, server = ask(cli, [*arguments, *where], most=2)
        assert all_["meta"]["total_matching"] > 2 and not all_["meta"]["partial"] and any("objectIds" in a for a in server.asked)
        assert not any("geometry" in a and "resultOffset" in a for a in server.asked)
        lost, _ = ask(cli, [*arguments, *where], unsent=3)
        assert lost["meta"]["partial"] and "counted" in lost["meta"]["warnings"][0]

    ask(cli, [*arguments, "--page", "99"], 2)
    for bad in (["--limit", "0"], ["--limit", "9999"], ["--page", "0"], ["--nonsense"], ["--limit", ""]):
        ask(cli, [*arguments, *bad], 2)
    first, _ = ask(cli, [*arguments, "--limit", "1"])
    assert first["meta"]["returned"] == 1 and first["meta"]["has_more"] and not first["meta"]["complete"]
    second, _ = ask(cli, [*arguments, "--limit", "1", "--page", "2"])
    assert second["results"] != first["results"]
    if spatial:
        for bad in (["--lat", "-43.5"], ["--lat", "-36.85", "--lon", "174.76"], ["--radius", "50"], ["--bbox", "1,2,3"],
                    ["--lat", "172.6", "--lon", "-43.5"], ["--bbox", "174,-37,175,-36"], ["--lat", "nan", "--lon", "172.6"],
                    ["--bbox", "172.6,-43.6,172.7,-43.5", "--lat", "-43.53", "--lon", "172.63"],
                    ["--lat", "-43.53", "--lon", "172.63", "--radius", "0"]):
            ask(cli, [*arguments, *bad], 2)
        nothing, _ = ask(cli, [*arguments, "--lat", "-43.53", "--lon", "172.63"], match=lambda a, f: "geometry" not in a)
        assert nothing["results"] == [] and nothing["meta"]["total_matching"] == 0 and nothing["meta"]["complete"]
        assert "No matching records" in text(cli, [*arguments, "--lat", "-43.53", "--lon", "172.63"],
                                             match=lambda a, f: "geometry" not in a)


def smoke(cli, fixture_check, live) -> int:
    """Fixture assertions first, then live questions. A source that cannot be reached is a skip, a wrong answer is not."""
    fixture_check()
    print("[PASS] fixture records parse as expected")
    failed = False
    for name, arguments, check in live:
        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main([*arguments, "--json"])
        data = json.loads(out.getvalue())
        if code in (4, 5):
            print(f"[SKIP] {name}: {data['error']['message']}")
            continue
        try:
            assert code == 0, data.get("error")
            check(data)
        except (AssertionError, KeyError, IndexError, TypeError) as exc:
            print(f"[FAIL] {name}: {type(exc).__name__} {exc}")
            failed = True
        else:
            print(f"[PASS] live {name}: {data['meta']['total_matching']} matching, data to {data['meta'].get('latest_data')}")
    return int(failed)


def refused(call, *arguments) -> str:
    try:
        call(*arguments)
    except (gis.InvalidInput, ValueError) as exc:
        return str(exc)
    raise AssertionError(f"accepted {arguments}")


def reader_checks():
    """The parts of gis.py that do not depend on the layer."""
    # A missing optional attribute must not cost a whole feature.
    layer = gis.Layer("https://example.org", "Council", "id", {"note": ("Note", "text")}, "")
    rows = [{"attributes": {"id": 1}}, {"attributes": {"id": 2, "Note": "ok"}}]
    result = gis.tidy(rows, layer, None, layer.url, 2, 2)
    assert len(result.rows) == 2 and result.rows[0]["note"] is None
    # A truncated ID list or a different record with the same count cannot prove completeness.
    data = {"fields": [{"name": "id"}, {"name": "Note"}], "features": rows[1:]}
    for listing in ({"objectIds": [2], "exceededTransferLimit": True}, {"objectIds": [1]}):
        with patch.object(gis, "call", side_effect=[(listing, ""), (data, ""), (data, "")]):
            assert refused(gis.read, layer)
    assert gis.fold("Ōtākaro\u2019s  Tce, N\u014dti") == "otakaros tce noti"
    assert gis.choose("TRACK", ["Track", "Track 2"], "x") == ["Track"] and gis.choose("trac", ["Track", "Track 2", "Hut"], "x") == ["Track", "Track 2"]
    assert "Published values: Hut" in refused(gis.choose, "pool", ["Hut"], "x") and refused(gis.choose, "?", ["Hut"], "x")
    # New Zealand time either side of daylight saving, the councils' 1900 placeholder and impossible values
    assert gis.value(1656590400000, "day") == "2022-07-01" and gis.value(1782820800000, "time") == "2026-07-01T00:00:00+12:00"
    assert gis.value(1798542000000, "time") == "2026-12-30T00:00:00+13:00" and gis.value(-2209030200000, "day") is None
    with patch.object(gis, "utcnow", lambda: NOW):
        for raw, kind in ((32966262000000, "past_day"), ("2026", "day"), (float("nan"), "day"), (True, "count"), (-1, "count"),
                          (1.5, "count"), ("7", "amount"), (10 ** 20, "day"), (7, "text")):
            try:
                gis.value(raw, kind)
            except (ValueError, OverflowError):
                continue
            raise AssertionError((raw, kind))
    assert gis.value(0, "count") == 0 and gis.value(0.0, "amount") == 0 and gis.value("  ", "text") is None
    square = {"rings": [[[172.6, -43.5], [172.7, -43.5], [172.7, -43.6], [172.6, -43.6], [172.6, -43.5]],
                        [[172.64, -43.54], [172.64, -43.56], [172.66, -43.56], [172.66, -43.54], [172.64, -43.54]]]}
    assert gis.distance(square, -43.52, 172.62) == 0 and 700 < gis.distance(square, -43.55, 172.65) < 1200  # in the hole
    assert 10_900 < gis.distance({"x": 172.6, "y": -43.5}, -43.6, 172.6) < 11_300
    assert 7_900 < gis.distance({"paths": [[[172.6, -43.4], [172.6, -43.6]]]}, -43.5, 172.7) < 8_200
    shape = gis.geojson(square)
    assert shape["type"] == "MultiPolygon" and len(shape["coordinates"]) == 1 and len(shape["coordinates"][0]) == 2
    assert shape["coordinates"][0][0][1] == [172.6, -43.6]  # the outer ring now runs anticlockwise
    refused(gis.place, {"x": float("nan"), "y": -43.5}, None), refused(gis.place, {"rings": []}, None)
    refused(gis.place, {"x": 1570000, "y": 5180000}, None)

    def homes(*found):
        names = ("StreetNumberAlphaNumeric", "RoadNamePrefix", "RoadName", "RoadNameSuffix", "LocalityName")
        rows = [{"attributes": dict(zip(names, row), StreetAddress=" ".join(x for x in row[:4] if x)),
                 "geometry": {"x": 172.6 + i / 100, "y": -43.5}} for i, row in enumerate(found)]
        fields = [{"name": n} for n in (*names, "StreetAddress")]
        return patch.object(gis.nzfetch, "fetch_json", lambda url, **k: {"fields": fields, "features": rows})

    with homes(("2/9", None, "Bay", "Road", "Lyttelton"), ("9", None, "Bay", "Road", "Lyttelton"), ("9", None, "Bay", "Lane", "Sumner"),
               ("9A", None, "Bay", "Road", "Lyttelton")):
        assert gis.locate("9 Bay Rd") == (-43.5, 172.61, "9 Bay Road, Lyttelton")
        assert gis.locate("Flat 2/9 Bay Road, Lyttelton, Christchurch 8082")[2] == "9 Bay Road, Lyttelton"
        assert gis.locate("9a bay road")[2] == "9A Bay Road, Lyttelton"
        assert "Lyttelton" in refused(gis.locate, "9 Bay") and "Sumner" in refused(gis.locate, "9 Bay")
        assert "; 9 Bay Road, Lyttelton" in refused(gis.locate, "9 Bay Road, Sumner")
        assert "not in the council's" in refused(gis.locate, "9 Cliff Road")
        for bad in ("Bay Road", "nowhere", "9", "9 , Sumner"):
            assert "suburb" in refused(gis.locate, bad)
    assert gis.like("rue de la mare") == "'%M%_R_%'" and gis.like("cuba street south") == "'%C%_B_%'" and gis.like("bay terrace") == "'%B%_Y%'"
    assert gis.like("oneill avenue") == "'%_%N__LL%'" and gis.like("regents park drive") == "'%R%_G_NT%S%'"
    with patch.object(gis.nzfetch, "fetch_json", lambda url, **k: {"features": []}):
        assert "not in the council's" in refused(gis.locate, "9 Bay Road")
    with homes(("5", None, "Ōtākaro", "Place", "Avonside")):
        assert gis.locate("5 Otakaro Pl")[2] == "5 Ōtākaro Place, Avonside"
