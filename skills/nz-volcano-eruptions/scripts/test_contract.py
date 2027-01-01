#!/usr/bin/env python3
"""Offline GVP WFS and matched-report checks."""
import copy
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text())
V, E = SAMPLE["volcanoes"], SAMPLE["eruptions"]


def replies(volcanoes, eruptions, redirect=lambda url: url):
    def reply(url, **kwargs):
        source = volcanoes if "Holocene_Volcanoes" in url else eruptions
        if isinstance(source, Exception):
            raise source
        return json.dumps(source).encode(), "application/json", redirect(url)

    return patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply)


def read(*args, volcanoes=V, eruptions=E, redirect=lambda url: url):
    with replies(volcanoes, eruptions, redirect):
        return cli.run([*args, "--json"])


def fixtures():
    blank = json.loads((SKILL / "tests/fixtures/empty.json").read_text())
    no_sites = json.loads((SKILL / "tests/fixtures/empty-volcanoes.json").read_text())
    with replies(no_sites, AssertionError("Unexpected second query")) as fetch:
        doc = cli.run([])
        assert fetch.call_count == 1 and not doc.get("error") and not doc["results"]
    assert read(eruptions=blank, redirect=lambda url: url.replace("+", "%20"))["results"] == []
    for redirect in (lambda url: url.replace("Zealand", "Caledonia"),
                     lambda url: url.split("&cql_filter=")[0] if "Eruptions" in url else url):
        assert read(eruptions=blank, redirect=redirect)["error"]["code"] == 6
    for bad in (dict(blank, links=[{"rel": "next"}]), dict(blank, error="down"), {}):
        assert read(eruptions=bad)["error"]["code"] == 6
    assert read(eruptions=dict(E, links=[{"rel": "Next", "href": "page2"}]))["error"]["code"] == 6
    damaged = copy.deepcopy(V)
    damaged["features"][0]["properties"]["Volcano_Name"] = None
    assert read(volcanoes=damaged, eruptions=blank)["error"]["code"] == 6
    empty = read(eruptions=blank)
    assert empty["results"] == [] and "listed" in empty["meta"]["notice"]
    import io
    from contextlib import redirect_stdout
    for flags in (["--json"], []):
        with replies(V, blank), redirect_stdout(io.StringIO()) as out:
            assert cli.main([*flags]) == 0
        assert "No eruptions listed" in out.getvalue()
    data = read()
    assert data["meta"]["matches"] == 5 and not data["meta"]["partial"]
    assert data["meta"]["latest_data"] == "2019" and data["meta"]["paging_complete"]
    first = data["results"][0]
    assert first["eruption_number"] == 22338 and first["vei_max"] == 2
    assert cli.describe(first["start"]) == "2019-12-09" and first["start"] == first["end"]
    assert read("--volcano", "white island", "--year", "2019")["results"] == [first]
    # Preserve literal fragments of dual names, even at a slash boundary.
    for fragment in ("/", "i/", "/White"):
        assert read("--volcano", fragment)["results"] == [first]
    for query in ("Whakaari–White Island", "Whakaari / White Island", "Mt. Whakaari"):
        result = read("--volcano", query)
        assert result["results"] == [first] and result["meta"]["matched_field"] == "volcano"
    local = copy.deepcopy(E)
    local["features"][0]["properties"]["ActivityArea"] = "Tarawera (Wahanga-Waimangu fissure)"
    area = read("--volcano", "Mount Tarawera", "--year", "1936", eruptions=local)
    assert area["meta"]["matched_field"] == "area" and "activity areas" in area["meta"]["notice"]
    assert [r["eruption_number"] for r in area["results"]] == [14679]
    assert read("--volcano", "Wāhanga–Waimangu", eruptions=local)["results"] == area["results"]
    local["features"][0]["properties"]["ActivityArea"] = "Taupo"
    assert read("--volcano", "Taupo", "--year", "1936", eruptions=local)["error"]["code"] == 2
    young, old = read("--volcano", "Taupō")["results"]
    assert young["vei_max"] == 0 and young["end"] is None and young["start"]["month"] is None
    assert old["start"]["uncertainty_years"] == 13 and old["start"]["uncertainty_days"] == 20
    bce, = read("--year", "-9850")["results"]
    assert bce["start"]["year_modifier"] == "?" and bce["vei_max"] is None
    assert cli.describe(bce["start"]) == "9850 BCE (?)"
    assert cli.describe(dict(bce["start"], year_modifier="<")) == "9850 BCE (in or before)"
    assert cli.describe(dict(first["end"], day_modifier=">")) == "2019-12-09 (on or after)"
    assert cli.describe(dict(first["start"], day_modifier="<")) == "2019-12-09 (on or before)"
    assert read("--year", "1936")["results"][0]["activity_type"] == "Uncertain Eruption"


def hostile():
    with replies(V, E), TestCase().assertRaises(ValueError):
        cli.fetch(cli.query("Eruptions", "Volcano_Number=241040", 1))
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
        assert read("--volcano", "missing", eruptions=bad)["error"]["code"] == 6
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
