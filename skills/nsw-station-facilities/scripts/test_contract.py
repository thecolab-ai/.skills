#!/usr/bin/env python3
"""Exercise the CLI against trimmed public rows and broken downloads."""
import io
import json
import runpy
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE


def check(code, *argv, body=SAMPLE, plain=False, failure=None, catalogue=cli.CATALOGUE, final=cli.URL, **edits):
    record = dict(url=cli.URL, format="CSV", size=len(body), last_modified="2020-12-17T22:25:17")
    record.update(edits)
    package = {"success": True, "result": {"resources": [record]}}
    out = io.StringIO()
    replies = [(json.dumps(package).encode(), "", catalogue), failure or (body, "", final)]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), redirect_stdout(out):
        args = list(argv) if any(a.startswith("--format") for a in argv) else [*argv, "--json"]
        assert cli.main(list(argv) if plain else args) == code, out.getvalue()[:400]
    if plain:
        return out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["total"] == 3 and "stale" in data["meta"]["warning"]
    return data


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    # Exercise both smoke labels offline so the runner counts each check.
    central = check(0, "Central", body=SAMPLE.replace(b"Wondabyne", b"Central").replace(b"225010", b"200060"))
    with patch.object(cli, "lookup", return_value=central), redirect_stdout(io.StringIO()) as log:
        runpy.run_path(str(Path(__file__).with_name("smoke_test.py")), run_name="__main__")
    assert "[PASS] fixture " in log.getvalue() and "[PASS] live " in log.getvalue()
    check(6, "station", catalogue=cli.CATALOGUE.split("?")[0])
    check(6, "station", final=cli.URL + ".old")
    check(0, "station", catalogue=cli.CATALOGUE.replace("?", "/?"))
    header = SAMPLE.splitlines()[0]
    for body in (header, SAMPLE.splitlines(True)[0]):
        check(6, "225010", body=body)
    check(6, "225010", "--format", "geojson", body=header)
    row, = check(0, "225010", "--format", "json")["results"]
    assert row["name"] == "Wondabyne Station" and "phone" not in row
    assert (row["morning_peak"], row["afternoon_peak"]) == ("6am-10am", "3pm-7pm")
    assert "morning 6am-10am | afternoon 3pm-7pm" in check(0, "225010", plain=True)
    assert check(0, "WONDAB", "--format=json")["results"] == [row]
    sample = SAMPLE.replace(b"Wondabyne", b"Paddy's-Markets")
    for query in ("Paddys Markets", "Paddy’s Markets"):
        assert check(0, query, body=sample)["results"][0]["name"] == "Paddy's-Markets Station"
    check(2, "’")
    feature, = check(0, "--bbox", "151,-34,151.2,-33.8", "--format", "geojson")["features"]
    assert feature["geometry"]["coordinates"] == [151.1281726, -33.84367442]
    assert feature["properties"]["morning_peak"] is feature["properties"]["afternoon_peak"] is None
    assert "Skipped locations 1" in check(0, "Abbotsford", body=SAMPLE.replace(b"-34.92748", b"NaN"), plain=True)
    check(2)
    check(2, "225")
    check(2, "unknown")
    check(2, "Abbotsford", "--bbox", "138,-35,139,-34")
    check(2, "--bbox", "151,-35,150,-34")
    check(6, "station", size=len(SAMPLE)+1)
    check(6, "station", last_modified="2999-01-01")
    check(6, "station", format=None)
    blank = SAMPLE.replace(b"False", b"", 1)
    bad = check(0, "Abbotsford", body=blank)
    assert bad["results"][0]["short_platform"] is None and bad["meta"]["warnings"]
    assert check(0, "225010", body=blank)["results"] == [row]
    for value in (SAMPLE.replace(b"-34.92748", b"NaN"), SAMPLE.replace(b"50001", b"225010")):
        assert check(0, "Abbotsford", body=value)["meta"]["skipped"]
    access = SAMPLE.replace(b"This location is Not Accessible |,Coach", b",Coach")
    assert check(0, "50001", body=access)["results"][0]["accessibility"] is None
    assert check(0, "Abbotsford", body=SAMPLE[:-6])["meta"]["partial"]
    for bad in (b"", SAMPLE.splitlines()[0][:-1], SAMPLE.replace(b"TSN", b"id"), SAMPLE.replace(b"50001", b"225010")):
        check(6, "station", body=bad)
    check(4, "station", failure=cli.nzfetch.Blocked("403"))
    check(5, "station", failure=cli.nzfetch.FetchError("timeout"))
    assert check(4, "station", failure=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    print(json.dumps(audit))
