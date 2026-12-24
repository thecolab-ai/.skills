#!/usr/bin/env python3
"""Offline tests for complete, malformed and stale GTFS Realtime messages."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, NOW, fixtures

ROUTE = ("--route", "glnelg")


def check(code, *argv, feed=SAMPLE, now=NOW, failure=None):
    out = io.StringIO()
    with patch.object(cli, "time") as clock, patch.object(
        cli.nzfetch, "fetch_text", return_value=feed, side_effect=failure
    ), redirect_stdout(out):
        clock.time.return_value = now
        assert cli.main(list(argv) if any(a.startswith("--format") for a in argv) else [*argv, "--json"]) == code, out.getvalue()[:360]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    data = check(0, *ROUTE, "--format=json")
    row, = data["results"]
    assert data["meta"]["latest_data"] == "2026-12-23T23:06:22+10:30"
    assert data["meta"]["partial"] and data["meta"]["feed_age_seconds"] == 14
    assert row["trip_id"] == "1209954" and row["vehicle_id"] == "102"
    assert check(0, "--trip-id", "1209954", "--format", "json")["results"] == [row]
    feature, = check(0, "--bbox", "138.53,-35,138.56,-34.91", "--format", "geojson")["features"]
    assert feature["geometry"]["coordinates"] == [138.53421, -34.977737]
    assert feature["properties"] == row
    header = SAMPLE.split("entity {", 1)[0]
    overnight = check(0, *ROUTE, feed=header)
    assert overnight["results"] == [] and overnight["meta"]["latest_data"] == data["meta"]["latest_data"]
    assert overnight["meta"]["total"] == overnight["meta"]["returned"] == 0
    assert overnight["meta"]["partial"] and overnight["meta"]["paging_complete"]
    geo = check(0, "--bbox", "138.5,-35,138.7,-34.8", "--format", "geojson", feed=header)
    assert geo["type"] == "FeatureCollection" and geo["features"] == []
    check(6, *ROUTE, feed=header, now=1798029473)
    check(6, *ROUTE, feed=header, now=1798029381)
    for broken in (header[:-2], header.replace("FULL_DATASET", "DIFFERENTIAL"), header + "entity {"):
        check(6, *ROUTE, feed=broken)
    for suffix in ("e", "entit", "entity", "entity ", "entity {", 'entity { id: "V'):
        check(6, "--route", "281", feed=SAMPLE + "\n" + suffix)
    check(2)
    check(2, "--route", "  ")
    for args in (("--route", "GLN"), (*ROUTE, "--trip-id", "1204698")):
        empty = check(0, *args)
        assert empty["results"] == [] and empty["meta"]["total"] == 2
        assert "No matching" in empty["meta"]["warning"] and empty["meta"]["returned"] == 0
    empty_geo = check(0, "--bbox", "138.5,-34.8,138.6,-34.7", "--format", "geojson")
    assert empty_geo["features"] == [] and "No matching" in empty_geo["meta"]["warning"]
    check(2, "--bbox", "inf,-35,139,-34")
    check(2, "--trip-id", "")
    check(0, *ROUTE, now=1798029464)
    assert check(0, *ROUTE, now=1798029465)["meta"]["stale_excluded"] == 2
    check(6, *ROUTE, now=1798029473)
    check(6, *ROUTE, now=1798029381)
    no_fix = SAMPLE.replace("-34.909954", "0").replace("138.613", "0")
    assert check(0, *ROUTE, feed=no_fix)["meta"]["outside_region_excluded"] == 1
    old = SAMPLE.replace("1798029374", "1798029000", 1)
    assert check(0, "--route", "281", feed=old)["meta"]["stale_excluded"] == 1
    for label in ('label: ""', ''):
        assert check(0, *ROUTE, feed=SAMPLE.replace('label: "102"', label))["results"] == [row]
    for field, replacement in (("SCHEDULED", "CANCELED"), ("1798029374", "1798029383"),
                               ("20261223", "20260231"), ("-34.977737", "--"),
                               ("bearing:", "unknown: 1 bearing:"), ("latitude:", "other:")):
        mixed = SAMPLE.replace(field, replacement, 1)
        good = check(0, "--route", "281", feed=mixed)
        assert [r["trip_id"] for r in good["results"]] == ["1204698"]
        meta = good["meta"]
        assert meta["partial"] and meta["total"] == 2 and meta["skipped_count"] == 1
        assert meta["skipped_ids"] == ["V1209954102"] and "V1209954102" in meta["warning"]
    duplicate = check(0, *ROUTE, feed=SAMPLE.replace("V12046981020", "V1209954102"))
    assert duplicate["results"] == [row] and duplicate["meta"]["skipped_ids"] == ["V1209954102"]
    missing = check(0, *ROUTE, feed=SAMPLE.replace('id: "V12046981020"', ''))
    assert missing["results"] == [row] and missing["meta"]["skipped_ids"] == ["#2"]
    for bad in ("", SAMPLE[:-6], SAMPLE.replace("FULL_DATASET", "DIFFERENTIAL"),
                SAMPLE.replace("SCHEDULED", "CANCELED"), SAMPLE.replace("latitude", "other"),
                SAMPLE.replace("1798029374", "1798029383"), SAMPLE.replace("20261223", "20260623")):
        check(6, *ROUTE, feed=bad)
    check(4, *ROUTE, failure=cli.nzfetch.Blocked("403"))
    check(5, *ROUTE, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, *ROUTE, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
