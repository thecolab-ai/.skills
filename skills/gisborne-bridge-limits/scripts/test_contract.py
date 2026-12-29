#!/usr/bin/env python3
"""Offline checks for bridge restrictions, filters and failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/limits.html").read_text(encoding="utf-8")


def invoke(reply, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]), redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    code, data = invoke(PAGE, "--road", "sample")
    assert code == 0 and data["meta"]["total"] == 2 and data["meta"]["latest_data"].endswith("+12:00")
    first, second = data["results"]
    assert first["axle_limit_kg"] == 7000 and first["gross_limit_kg"] == 12345
    assert first["speed_kmh"] == 10 and first["route_position_m"] == "00-105"
    assert first["gross_limit_percent_as_printed"] == "40 Cl1"
    assert second["speed_kmh"] is second["axle_limit_kg"] is second["gross_limit_kg"] is None
    assert second["spacing_note"] == "Trucks 50m apart" and second["route_position_m"] is None
    assert invoke(PAGE, "--bridge", "First")[1]["results"] == [first]
    assert invoke(PAGE, "--bridge", "Fir")[0] == 2
    assert invoke(PAGE, "--road", " ")[0] == 2
    varied = (PAGE.replace("00-105", "00 - 105").replace(">10<", ">10 km/h<")
              .replace("40 Cl1", "40% Cl1").replace("Trucks 50m apart", "One truck at a time")
              .replace(">-<", ">–<").replace("7,000", "N/A"))
    a, b = invoke(varied)[1]["results"]
    assert a["speed_kmh"] == 10 and a["gross_limit_percent_as_printed"] == "40% Cl1"
    assert a["route_position_m"] == "00 - 105" and a["axle_limit_kg"] is b["axle_limit_kg"] is None
    assert b["spacing_note"] == "One truck at a time" and b["speed_kmh"] is None
    a, b = invoke(PAGE.replace("7,000", "7,00").replace("40 Cl1", "40 kg"))[1]["results"]
    assert a["axle_limit_kg"] is a["gross_limit_percent_as_printed"] is None
    assert "7,00" in a["warning"] and "40 kg" in a["warning"] and b == second
    for bad in ("", PAGE[:-10], PAGE.replace("kgs", "tonnes"),
                PAGE.replace("2026", "2099"), PAGE.replace('headers="table34148r1c5"', 'headers="other"'),
                PAGE.replace("44 Tonnes", "40 Tonnes"),
                PAGE + '<a rel="next">Next</a>', PAGE.replace("</html>", "<a href='?p=2' rel='next'>2</a></html>")):
        assert invoke(bad)[0] == 6
    assert invoke(cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(cli.nzfetch.FetchError("timeout"))[0] == 5


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
