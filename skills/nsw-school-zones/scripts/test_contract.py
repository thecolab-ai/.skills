#!/usr/bin/env python3
"""Exercise the lookup offline against a reduced NSW export."""
import io
import json
import zipfile
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import DATA, ZIP, fixtures

POINT = ["9", "--point", "151.052", "-33.805"]


def alter(name, change):
    result = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(ZIP)) as src, zipfile.ZipFile(result, "w") as out:
        for f in src.namelist():
            b = src.read(f)
            if f == name:
                b = change(b)
            if b is not None:
                out.writestr(f, b)
    return result.getvalue()


def invoke(code, args=POINT, body=ZIP, now=datetime(2026, 12, 23), exc=None, extra=False, catalogue=cli.API, archive=cli.ZIP):
    data = deepcopy(DATA)
    data["result"]["resources"][0]["size"] = len(body)
    if extra:
        data["result"]["resources"] *= 2
    out = io.StringIO()
    replies = [exc or (json.dumps(data).encode(), "application/json", catalogue), (body, "", archive)]
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
        clock.now.return_value = now
        assert cli.main([*args, "--json"]) == code, out.getvalue()[:300]
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    result = invoke(0)
    assert result["meta"]["stale"] and result["results"][0]["school_id"] == "8905"
    assert invoke(0, ["“Yēar–9”", *POINT[1:]])["results"] == result["results"]
    for bad in ("Year −9", "Year -9", "“−9”", "Year&#8722;9", "1’2", "–9"):
        invoke(2, [bad, *POINT[1:]])
    grades = result["results"][0]["grade_values"]
    assert grades["K"] == grades["8"] == "0" and grades["9"] == grades["12"] == "2027"
    kindergarten = invoke(0, ["Kindergarten", "--bbox", "146.36,-36.04,146.39,-36.01"])
    assert kindergarten["results"][0]["grade_values"]["K"] == "Y"
    for filename, change in (
        ("primary.dbf", lambda b: b.replace(b"YYYYYYY", b"?YYYYYY")),
        ("primary.dbf", lambda b: b.replace(b"20200404", b"20209999")),
        ("primary.dbf", lambda b: b.replace(b"Corowa", b"Corow\xff")),
        ("primary.shp", lambda b: b[:108] + bytes(4) + b[112:]),
    ):
        broken = alter("catchments_" + filename, change)
        partial = invoke(0, body=broken)
        assert partial["results"] == result["results"]
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1
        assert meta["skipped_records"][0].startswith("primary record 1 1659 Corow")
        assert "Skipped 1" in meta["warning"]
    broken = alter("catchments_future.dbf", lambda b: b.replace(b"2027", b"2020"))
    invoke(6, body=broken)
    partial = invoke(0, ["Yr7", "--point", "151.1375", "-33.9684", "--format", "geojson"], body=broken)
    assert partial["meta"]["skipped_records"] == ["future record 1 8905 Cumberland HS"]
    assert partial["features"][0]["properties"]["grade_values"]["7"] == "Y"
    assert not invoke(0, now=datetime(2026, 10, 4))["meta"]["stale"]
    assert invoke(0, ["7", "--point", "151.1375", "-33.9684"])["results"][0]["name"] == "Moorefield GHS"
    box = invoke(0, ["k", "--bbox", "146.36,-36.04,146.39,-36.01", "--format", "geojson"])
    assert box["type"] == "FeatureCollection" and box["features"][0]["properties"]["name"] == "Corowa SPS"
    shell = [(0, 0), (3, 0), (3, 3), (0, 3), (0, 0)]
    hole = [(1, 1), (1, 2), (2, 2), (2, 1), (1, 1)]
    assert cli.relation([shell, hole], (1, 1.5), None) == "boundary"
    assert not cli.relation([shell, hole], (1.5, 1.5), None)
    assert not cli.relation([shell, hole], None, (1.2, 1.2, 1.8, 1.8))
    assert cli.relation([shell, hole], None, (-1, 1.5, 4, 1.6)) == "intersects"
    for args in ([], ["−1", *POINT[1:]], ["8", *POINT[1:]], ["13", *POINT[1:]], ["9", "--point", "nan", "-33"],
                 ["K", "--bbox", "144,-35,141,-36"], POINT + ["--bbox", "144,-39,145,-37"]):
        invoke(2, args)
    assert invoke(0, now=datetime(2027, 5, 1))["meta"]["stale"]
    invoke(6, now=datetime(2026, 9, 1))
    invoke(6, body=ZIP[:400])
    invoke(6, extra=True)
    invoke(6, catalogue=cli.API.split("?")[0])
    invoke(6, archive=cli.ROOT)
    invoke(0, catalogue=cli.API.replace("?", "/?"), archive=cli.ZIP + "?download=1")
    for name, change in [("primary.shx", lambda b: None), ("future.shp", lambda b: b[:-8]),
                         ("future.dbf", lambda b: b.replace(b"YEAR9", b"OTHER")),
                         ("secondary.prj", lambda b: b.replace(b"4283", b"9999"))]:
        invoke(6, body=alter("catchments_" + name, change))
    invoke(4, exc=cli.nzfetch.Blocked("403"))
    invoke(5, exc=cli.nzfetch.FetchError("timeout"))
    assert invoke(4, exc=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    report["checks"].extend(["grade", "future", "shape", "holes", "archive", "freshness", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


def check_empty():
    import struct

    def without_rows(layers):
        output = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(ZIP)) as src, zipfile.ZipFile(output, "w") as out:
            for name in src.namelist():
                raw = src.read(name)
                if name.split(".")[0] in layers:
                    if name.endswith(".dbf"):
                        start, = struct.unpack_from("<H", raw, 8)
                        raw = raw[:4] + struct.pack("<I", 0) + raw[8:start] + raw[-1:]
                    elif name.endswith((".shp", ".shx")):
                        raw = raw[:24] + struct.pack(">I", 50) + raw[28:100]
                out.writestr(name, raw)
        return output.getvalue()

    empty = without_rows({"catchments_" + layer for layer in cli.LAYERS})
    vacant = invoke(0, body=empty)
    assert not vacant["results"] and "Coverage unknown" in vacant["meta"]["warning"]
    for layer in ("primary", "secondary"):
        partial = invoke(0, body=without_rows({"catchments_" + layer}))
        assert partial["results"][0]["layer"] == "future"
        assert "No zones listed in " + layer in partial["meta"]["warning"]
    invoke(6, archive=cli.ZIP + "?year=2010")
    mixed = invoke(0, ["7", "--point", "151.1375", "-33.9684"], body=without_rows({"catchments_future"}))
    assert mixed["results"] and "No zones listed in future" in mixed["meta"]["warning"]
    invoke(6, body=alter("catchments_future.shx", lambda b: b[:24] + struct.pack(">I", 50) + b[28:100]))

if __name__ == "__main__":
    check_empty()
    raise SystemExit(main())
