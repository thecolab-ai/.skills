#!/usr/bin/env python3
"""Offline Hastings roadworks integrity and filter checks."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

from zoneinfo import ZoneInfoNotFoundError

# Exercise the repository fallback even when the host has a zone database.
with patch("zoneinfo.ZoneInfo", side_effect=ZoneInfoNotFoundError("Pacific/Auckland")):
    import cli
from smoke_test import fixtures, replies, ROAD
from contract_test import audit_skill


def check(args, code=0, pages=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_json", side_effect=pages or replies()):
        assert cli.main(args) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.SERVICE)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def main():
    fixtures()
    for fmt in (["--json"], ["--format", "json"], ["--format=json"]):
        assert len(check(ROAD + fmt)["results"]) == 2
        check(fmt, 2)
        check(ROAD + fmt, 5, [next(replies()), cli.nzfetch.FetchError("timeout")])
    box = ["--bbox", "176,-40,177,-39"]
    args = ROAD + ["--json"]
    geo = check(box + ["--format", "geojson"])
    assert [f["geometry"]["type"] for f in geo["features"]] == ["Point", "LineString"]
    assert all("esriGeometryEnvelope" in s["source_url"] for s in geo["meta"]["layers"])
    for bad in (["--road", "unknown"], ["--road", " "], ["--bbox", "nan,2,3,4"], ["--bbox", "1,2,3,1"]):
        check([*bad, "--json"], 2)
    empty = list(replies())
    for i in (1, 4):
        empty[i] = {"objectIds": []}
        empty[i+1] = {"type": "FeatureCollection", "features": []}
    assert "Works unknown" in check(box + ["--json"], 0, empty)["meta"]["notice"]
    check(args, 6, empty)
    for response in ({}, {"error": {"code": 500}}, {"objectIds": [2]}, {"objectIds": [1, 2]},
                     {"objectIds": [1, 1]}, {"exceededTransferLimit": True, "objectIds": [1]}):
        pages = list(replies())
        pages[4] = response
        check(args, 6, pages)
    for key in ("Roadname", "StartDate", "SectionOfRoad", "Description", "STATUS"):
        pages = deepcopy(list(replies()))
        del pages[2]["features"][0]["properties"][key]
        check(args, 6, pages)
    for stamp in ("2027", None, 123, 1814400000000):
        pages = deepcopy(list(replies()))
        pages[2]["features"][0]["properties"]["StartDate"] = stamp
        check(args, 6, pages)
    for delta in (-121, 1):
        pages = list(replies())
        pages[3]["editingInfo"]["dataLastEditDate"] += 86_400_000 * delta
        check(args, 6, pages)
    pages = deepcopy(list(replies()))
    pages[5]["features"][0]["geometry"]["coordinates"].pop()
    check(args, 6, pages)
    check(args, 4, [cli.nzfetch.Blocked("blocked")])
    limited = check(args, 4, [cli.nzfetch.RateLimited("429", retry_after="120")])
    assert limited["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    main()
    print("[PASS] fixture dates, scope, geometry, incomplete and blocked responses")
