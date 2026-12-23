#!/usr/bin/env python3
"""Verify a trimmed council sample, including the unlisted Pallara capacity."""
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
META, ROWS = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))


def run(*args, expected=0, rows=ROWS, meta=META):
    with patch.object(cli, "fetch", side_effect=[meta, rows]):
        data = cli.lookup(list(args))
    assert data.get("error", {}).get("code", 0) == expected, data
    assert data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["results"] == []
    return data


def check_fixtures():
    full = run()
    meta = full["meta"]
    assert meta["returned"] == meta["total"] == 3 and meta["paging_complete"]
    assert meta["latest_data"].startswith("2026-09-30") and meta["dataset_modified"].startswith("2026-12-18")
    pallara = run("--suburb", "Pallara")
    assert pallara["meta"]["partial"] and pallara["meta"]["skipped_count"] == 0
    one, two = sorted(pallara["results"], key=lambda r: r["site"])
    assert one["dataset_capacity_people"] is None and one["unknown"] == ["dataset_capacity_people"]
    assert two["dataset_capacity_people"] == 46
    city = run("--name", "city skyline", "--suburb", "kangaroo point")
    assert not city["meta"]["partial"]
    row, = city["results"]
    assert row["wheelchair_accessible"] == "YES" and row["marquee_permitted"] == "NO"
    assert row["dataset_capacity_people"] == 46 and row["power_type_available"] == "NO POWER AVAILABLE"
    box = run("--bbox", "153.03,-27.48,153.04,-27.47", "--format", "geojson")
    feature, = box["features"]
    assert feature["geometry"] == {"type": "Point", "coordinates": row["coordinates"]}
    assert feature["properties"] == row
    for args in (("--name", " "), ("--name", "unknown"), ("--suburb", "Brisbane"),
                 ("--bbox", "0,0,1,1"), ("--bbox", "1,nan,2,2")):
        run(*args, expected=2)
    for rows in ([], ROWS[:-1], ROWS + ROWS, [ROWS[0]] * 3, [{"site": "renamed"}] * 3):
        run(rows=rows, expected=6)
    duplicates = deepcopy(ROWS)
    other, repeated = [r for r in duplicates if r["suburb"] == "PALLARA"]
    repeated["sap_equipment"] = other["sap_equipment"]
    unique = run("--name", "city skyline", rows=duplicates)
    assert unique["results"] == [row]
    assert unique["meta"]["partial"] and unique["meta"]["skipped_count"] == 2
    assert {s["site_id"] for s in unique["meta"]["skipped"]} == {other["sap_equipment"]}
    assert len({s["row"] for s in unique["meta"]["skipped"]}) == 2
    run("--suburb", "Pallara", rows=duplicates, expected=6)
    for key in ("modified", "data_processed"):
        m = deepcopy(META)
        m["metas"]["default"][key] = "2099-01-01T00:00:00Z"
        run(meta=m, expected=6)
    m = deepcopy(META)
    m["metas"]["default"]["data_processed"] = "2020-01-01T00:00:00Z"
    assert "over 180 days" in run(meta=m)["meta"]["scope"]
    damaged = [dict(r, park_name=None) if r["sap_equipment"] == row["site_id"] else r for r in ROWS]
    partial = run(rows=damaged)
    assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["returned"] == 2
    assert partial["meta"]["skipped"][0]["site_id"] == row["site_id"]
    run("--name", "city skyline", rows=damaged, expected=6)
    changed = [dict(r, accessible_toilet="MAYBE", site_capacity=True, geo_point_2d=None)
               if r["sap_equipment"] == row["site_id"] else r for r in ROWS]
    bad = run("--name", "city skyline", rows=changed)
    assert bad["meta"]["partial"] and bad["meta"]["skipped_count"] == 0
    assert set(bad["results"][0]["unknown"]) == {"accessible_toilet", "dataset_capacity_people", "coordinates"}
    run("--bbox", "153.03,-27.48,153.04,-27.47", rows=changed, expected=6)
    run(meta=cli.nzfetch.Blocked("403"), expected=4)
    run(rows=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = run(rows=cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
