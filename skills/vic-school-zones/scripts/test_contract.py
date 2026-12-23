#!/usr/bin/env python3
"""Offline spatial, archive and source checks."""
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
from smoke_test import PAGE, PRIMARY, fixtures

NOW = datetime(2026, 12, 23)
URL = cli.source(PAGE, "2027", NOW.date())[0]
POINT = ["--point", "144.774", "-37.737"]


def archive(data, omit=None):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        for layer in ["Primary_Integrated", *(f"Secondary_Integrated_Year{i}" for i in range(7, 13)), *cli.EXTRAS]:
            if layer == omit:
                continue
            name = layer + "_2027"
            item = deepcopy(data)
            item["name"] = name
            if layer in cli.EXTRAS:
                level = sorted(cli.EXTRAS[layer])[0]
                item["features"][0]["properties"]["Year_Level"] = level
            elif layer.startswith("Secondary"):
                item["features"][0]["properties"]["Year_Level"] = layer.split("Year")[1]
            z.writestr(name + ".geojson", json.dumps(item))
    return stream.getvalue()


def invoke(code, args=POINT, grade="prep", page=PAGE, body=None, now=NOW):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body if body is not None else archive(PRIMARY), "", URL)):
        clock.now.return_value = now
        assert cli.main(["2027", grade, *args, "--json"]) == code, out.getvalue()[:300]
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    assert invoke(0)["results"][0]["ENTITY_CODE"] == 1513901
    box = invoke(0, ["--bbox", "144.771,-37.739,144.777,-37.735", "--format", "geojson"])
    assert box["type"] == "FeatureCollection" and box["features"][0]["geometry"]["type"] == "Polygon"
    assert {r["layer"] for r in invoke(0, grade="7")["results"]} == {
        "Secondary_Integrated_Year7", "Standalone_singlesex", "Standalone_juniorsec"}
    square = [[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]
    assert cli.intersects(square, (-1, .2, 2, .4)) and not cli.intersects(square, (2, 2, 3, 3))
    assert cli.point_in_ring(square, 1, .5) == "boundary"
    for args in ([], ["--point", "nan", "-37"], ["--bbox", "140,-35,141,-36"],
                 ["--point", "147", "-37"], POINT + ["--bbox", "144,-39,145,-37"]):
        invoke(2, args=args)
    invoke(2, grade="13")
    invoke(2, now=datetime(2028, 1, 1))
    invoke(6, page=PAGE.replace("2027", "2026"))
    invoke(6, body=b"truncated")
    invoke(6, body=archive(PRIMARY, "Standalone_juniorsec"))
    for bad in (json.dumps(PRIMARY).replace("CRS84", "unknown"), json.dumps(PRIMARY).replace("2027", "2025"),
                json.dumps(PRIMARY).replace("P6", "5"), json.dumps(PRIMARY).replace("144.7756521", "120")):
        invoke(6, body=archive(json.loads(bad)))
    invoke(4, page=cli.nzfetch.Blocked("403"))
    invoke(5, page=cli.nzfetch.FetchError("timeout"))
    assert invoke(4, page=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    report["checks"].extend(["point", "intersection", "overlaps", "grade", "archive", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
