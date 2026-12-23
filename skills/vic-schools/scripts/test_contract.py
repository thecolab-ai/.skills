#!/usr/bin/env python3
"""Exercise the directory, pagination and errors offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, catalog, check_fixture, encode, fixture
from contract_test import run_contract_test


def check_filters():
    geo = fixture("--bbox", "144.3400898,-38.15241839,145,-38", "--format", "geojson")
    assert len(geo["features"]) == 1
    assert geo["features"][0]["geometry"]["coordinates"] == [144.3400898, -38.15241839]
    result = fixture("--sector", "government", "--type", "secondary", "--limit", "1")
    assert result["meta"]["truncated"] and result["meta"]["matched"] == 2
    assert fixture("--name", "geelong", today=date(2027, 1, 1))["meta"]["historical"]
    for args in [[], ["--name", "   "], ["--postcode", "3552"], ["--sector", "state"],
                 ["--type", "college"], ["--name", "unknown"], ["--bbox", "1,nan,3,4"]]:
        assert fixture(*args)["error"]["code"] == 2


def check_source():
    args = ["--name", "college"]
    size = len(encode(SAMPLE))
    incomplete = catalog(size)
    incomplete["result"]["count"] = 3
    for info in (catalog(size + 1), incomplete, {"success": False}):
        assert fixture(*args, info=info)["error"]["code"] == 6
    for bad in [dict(SAMPLE[0], X="NaN"), dict(SAMPLE[0], Address_Postcode=""),
                {k: v for k, v in SAMPLE[0].items() if k != "Address_Town"}]:
        assert fixture(*args, rows=[bad])["error"]["code"] == 6
    for error, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
                        (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_json", side_effect=error), redirect_stdout(out):
            assert cli.main(args + ["--json"]) == code
        data = json.loads(out.getvalue())
        assert not data["results"] and data["error"]["code"] == code
        if isinstance(error, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "30"


if __name__ == "__main__":
    check_fixture()
    check_filters()
    check_source()
    print("[PASS] school filters, releases, downloads and source errors")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
