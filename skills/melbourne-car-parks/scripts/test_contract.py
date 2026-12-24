#!/usr/bin/env python3
"""Exercise annual CLUE filters, grouping, second page and location gaps."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture, fixture, page
from contract_test import run_contract_test


def pages():
    rows = deepcopy(SAMPLE["sites"])
    groups = [dict(SAMPLE["areas"][0], records=1, known=1, clue_small_area=r["clue_small_area"],
                   total=r["parking_spaces"]) for r in rows]
    return [page(groups), page(rows)]


def check_sites():
    def sites(*args, sample=None):
        return fixture("sites", "2025", *args, pages=sample or pages())

    result = sites("--limit", "1")
    assert result["meta"]["partial"] and result["meta"]["total"] == 3
    assert result["results"][0]["parking_spaces"] == 3100
    data = pages()
    data[1]["results"][0]["location"] = None
    assert sites("--address", "hospital", "--format", "geojson", sample=data)["features"][0]["geometry"] is None
    result = sites("--bbox", "144.95,-37.83,144.96,-37.82", "--format", "geojson", sample=data)
    assert result["meta"]["partial"] and result["meta"]["unlocated_excluded"] == 1
    assert result["features"][0]["geometry"]["coordinates"] == [144.95834268816083, -37.82559018292292]
    for args in [("--address", " "), ("--area", "Unknown"), ("--limit", "0"), ("--bbox", "1,2,nan,4")]:
        assert sites(*args)["error"]["code"] == 2
    for field, value in [("property_id", "110469"), ("parking_spaces", 123), ("census_year", "2002"),
                         ("location", {"lon": 12, "lat": 145}), ("parking_type", "Residential")]:
        data = pages()
        data[1]["results"][0][field] = value
        assert sites(sample=data)["error"]["code"] == 6

    groups, rows = pages()
    groups["results"][0].update(records=2, known=2, total=2010)
    extra = dict(rows["results"][0], property_id="9999999", parking_spaces=10)
    rows["total_count"] = 4
    second = dict(total_count=4, results=[extra])
    with patch.object(cli, "PAGE", 3):
        data = sites(sample=[groups, rows, second])
        assert len(data["results"]) == 4 and "offset=3" in data["meta"]["queries"][-1]
        second["results"].clear()
        assert sites(sample=[groups, rows, second])["error"]["code"] == 6


def check_errors():
    assert fixture("areas", "2025", pages=[page([])])["error"]["code"] == 2
    assert fixture("areas", "3000")["error"]["code"] == 2
    for field in ("known", "records", "total", "clue_small_area", "census_year"):
        rows = deepcopy(SAMPLE["areas"])
        del rows[0][field]
        assert fixture("areas", "2025", pages=[page(rows)])["error"]["code"] == 6
    for error, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
                        (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_json", side_effect=error), redirect_stdout(out):
            assert cli.main(["areas", "2025", "--json"]) == code
        data = json.loads(out.getvalue())
        assert not data["results"] and data["error"]["code"] == code
        if isinstance(error, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "30"


if __name__ == "__main__":
    check_fixture()
    check_sites()
    check_errors()
    print("[PASS] annual parking, grouping, second page, incomplete capacity and network errors")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
