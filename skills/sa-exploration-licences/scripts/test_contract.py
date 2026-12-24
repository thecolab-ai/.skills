#!/usr/bin/env python3
"""Offline SARIG checks."""
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
EL = ["--el", "99991"]
BOX = ["--bbox", "138.8,-35,139.2,-34.6"]
NOW = datetime(2026, 12, 23, 14, 45, tzinfo=timezone.utc)


def run(code, args, data=PAGE, error=None):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_json", return_value=data, side_effect=error):
        clock.now.return_value = NOW
        result = cli.lookup(args)
    assert result.get("error", {}).get("code", 0) == code, result.get("error")
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == []
    return result


def fixtures():
    old = run(0, EL, dict(PAGE, timeStamp="2026-12-21T00:00:00Z"))
    assert "Stale" in old["meta"]["warning"] and old["results"]
    reply = run(0, EL)
    row, = reply["results"]
    assert row["el"] == 99991 and row["area_legal"] == 23.6 and row["expiry_date_passed"]
    assert row["renewal_application_date"] == "2026-11-03"
    assert reply["meta"]["expiry_checked_adelaide"] == "2026-12-24"
    assert "tenement_number%3D99991" in reply["meta"]["source_url"]
    geo = run(0, BOX + ["--format", "geojson"])
    assert geo["type"] == "FeatureCollection" and geo["meta"]["paging_complete"]
    assert geo["features"][0]["geometry"] == row["geometry"]
    print("[PASS] fixture EL identity, dates, map query and GeoJSON")
    for args in ([], EL + BOX, ["--el", "99 or 1=1"], ["--el", "EL"], ["--bbox", "1,2,1,3"]):
        run(2, args)
    run(2, BOX, dict(PAGE, features=[], numberMatched=0, totalFeatures=0, numberReturned=0, crs=None))
    run(2, BOX, dict(PAGE, numberMatched=51, totalFeatures=51))
    run(6, ["--el", "99992"])
    run(6, ["--bbox", "135,-30,136,-29"])
    for change in ({"numberReturned": 2}, {"totalFeatures": 2, "numberMatched": 2},
                   {"crs": None},
                   {"timeStamp": "2027-01-01T10:00:00Z"}):
        run(6, EL, dict(PAGE, **change))
    print("[PASS] fixture filters, count limit, stale and incomplete responses")
    both = dict(PAGE, numberReturned=2, numberMatched=2, totalFeatures=2,
                features=PAGE["features"] + deepcopy(PAGE["features"]))
    run(6, BOX, both)
    bad = both["features"][1]
    bad["properties"].update(tenement_number=99992, tenement_label="EL 99992",
                             area_legal=-1, tenement_expiry_date="invalid")
    bad["geometry"]["coordinates"][0][0].pop()
    answer = run(0, BOX, both)
    assert answer["meta"]["partial"] and answer["meta"]["skipped_count"] == 0
    assert answer["meta"]["returned"] == answer["meta"]["total"] == 2
    assert "tenement_expiry_date" in answer["results"][1]["unknown"]
    assert answer["results"][0] == row and answer["results"][1]["geometry"] is None
    assert answer["results"][1]["area_legal"] is None and answer["results"][1]["expiry_date_passed"] is None
    bad["properties"].pop("tenement_number")
    skipped = run(0, BOX, both)
    assert skipped["results"] == [row] and skipped["meta"]["skipped_count"] == 1
    assert skipped["meta"]["partial"] and skipped["meta"]["returned"] == 1
    missing = deepcopy(PAGE)
    missing["features"][0]["properties"].update(commodities_sought=None, renewal_application_date=None)
    gap = run(0, EL, missing)
    assert gap["meta"]["partial"] and gap["meta"]["skipped"] == []
    assert gap["results"][0]["unknown"] == ["commodities_sought"]
    print("[PASS] fixture partial and duplicate licences")
    run(4, EL, error=cli.nzfetch.Blocked("403"))
    run(5, EL, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert run(4, EL, error=limited)["error"]["retry_after"] == "15"
    print("[PASS] fixture blocked, unavailable and limited")


if __name__ == "__main__":
    result = audit_skill(ROOT)
    print(json.dumps(result))
    if not result["ok"]:
        raise SystemExit(1)
    fixtures()
