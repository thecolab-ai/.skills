#!/usr/bin/env python3
"""Check a trimmed sample and the live directory."""
import csv
import io
import json
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
TODAY = date(2026, 12, 23)


def encode(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=rows[0])
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode("cp1252")


def catalog(size):
    resource = {"format": "CSV", "release_date": "2026-10-19", "period_start": "2026-01-01",
                "period_end": "2026-12-31", "filesize": size,
                "url": "https://content.vic.gov.au/DE-School-Locations%20-2026"}
    dataset = {"name": "school-locations-2026", "license_title": "Creative Commons Attribution 4.0 International",
               "organization": {"name": "performance-and-evaluation-division"}, "resources": [resource]}
    return {"success": True, "result": {"count": 2, "results": [dataset, {"name": "school-locations-2025"}]}}


def fixture(*args, rows=SAMPLE, info=None, today=TODAY):
    data = encode(rows)
    with patch.object(cli.nzfetch, "fetch_json", return_value=info or catalog(len(data))), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(data, "text/csv", "")):
        return cli.read(args, today)


def check_fixture():
    data = fixture("--suburb", "bendigo", "--council", "greater bendigo")
    assert data["meta"]["matched"] == 1 and data["results"][0]["School_No"] == "7595"
    assert data["results"][0]["Address_Postcode"] == "3550"
    assert data["meta"]["latest_data"] == "2026-10-19"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture school directory")
    result = cli.read(["--sector", "Catholic", "--limit", "3"])
    if "error" in result:
        if result["error"]["code"] in (4, 5):
            print("[SKIP] network error", result["error"])
        else:
            raise SystemExit(result["error"])
    else:
        assert len(result["results"]) == 3 and result["meta"]["truncated"]
        print("[PASS] live school records", result["meta"]["directory_rows"], "Catholic", result["meta"]["matched"])
