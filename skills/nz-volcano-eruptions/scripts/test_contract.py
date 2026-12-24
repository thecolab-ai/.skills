#!/usr/bin/env python3
"""Offline GVP WFS and matched-report checks."""
import copy
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text())
V, E = SAMPLE["volcanoes"], SAMPLE["eruptions"]


def read(*args, volcanoes=V, eruptions=E):
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[volcanoes, eruptions]):
        return cli.run([*args, "--json"])


def fixtures():
    data = read()
    assert data["meta"]["matches"] == 5 and not data["meta"]["partial"]
    assert data["meta"]["latest_data"] == "2019" and data["meta"]["paging_complete"]
    first = data["results"][0]
    assert first["eruption_number"] == 22338 and first["vei_max"] == 2
    assert cli.describe(first["start"]) == "2019-12-09" and first["start"] == first["end"]
    assert read("--volcano", "white island", "--year", "2019")["results"] == [first]
    young, old = read("--volcano", "Taupō")["results"]
    assert young["vei_max"] == 0 and young["end"] is None and young["start"]["month"] is None
    assert old["start"]["uncertainty_years"] == 13 and old["start"]["uncertainty_days"] == 20
    bce, = read("--year", "-9850")["results"]
    assert bce["start"]["year_modifier"] == "?" and bce["vei_max"] is None
    assert read("--year", "1936")["results"][0]["activity_type"] == "Uncertain Eruption"


def hostile():
    for args in (["--year", "0"], ["--year", "2x"], ["--volcano", " "], ["--volcano", "missing"]):
        assert read(*args)["error"]["code"] == 2
    for changes in (dict(numberReturned=0), dict(numberMatched=6), dict(totalFeatures="unknown"),
                    dict(features=[]), dict(next="page2")):
        assert read(eruptions=dict(E, **changes))["error"]["code"] == 6
    wrong = copy.deepcopy(V)
    wrong["features"][0]["properties"]["Country"] = "Chile"
    assert read(volcanoes=wrong)["error"]["code"] == 6
    for field, value in (("Volcano_Name", None), ("StartDateDay", 32), ("StartDateYear", None),
                         ("ExplosivityIndexMax", -1), ("Volcano_Number", 999)):
        bad = copy.deepcopy(E)
        row = bad["features"][0]["properties"]
        row[field] = value
        result = read(eruptions=bad)
        assert result["meta"]["partial"] and result["meta"]["matches"] == 4
        assert result["meta"]["skipped"] == [{"eruption": row["Eruption_Number"]}]
    bad = copy.deepcopy(E)
    bad["features"][1] = bad["features"][0]
    assert read(eruptions=bad)["meta"]["skipped_count"] == 2
    assert read(volcanoes=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert read(eruptions=cli.nzfetch.FetchError("503"))["error"]["code"] == 5
    limited = read(eruptions=cli.nzfetch.RateLimited("429", retry_after="72"))
    assert limited["error"]["retry_after"] == "72"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
