#!/usr/bin/env python3
"""Offline council register and CLI checks."""
import io
import json
import sys
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def fixture():
    return json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())


def invoke(*args, expected=0, replies=None):
    out = io.StringIO()
    with patch.object(cli, "fetch", side_effect=replies or fixture()), redirect_stdout(out), \
            patch.object(cli, "datetime") as clock:
        clock.now.return_value.date.return_value = date(2026, 12, 24)
        code = cli.main(["search", *args])
    assert code == expected, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.API and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["results"] == [] and data["error"]["code"] == expected
    return data


def check_fixture():
    data = invoke("--suburb", "brisbane CITY", "--street", "edward", "--json")
    assert [r["key"] for r in data["results"]] == ["BCC3090", "BCC3095"]
    meta = data["meta"]
    assert meta["matched"] == 2 and meta["total"] == 5 and not meta["partial"]
    assert meta["latest_data"] == "2026-12-23"
    geo = invoke("--bbox", "153.027799,-27.469069,153.028,-27.469", "--format", "geojson")
    assert geo["type"] == "FeatureCollection" and len(geo["features"]) == 1
    assert geo["features"][0]["geometry"]["coordinates"] == [153.027799, -27.469069]


def check_streets():
    def keys(street):
        return [r["key"] for r in invoke("--street", street, "--json")["results"]]

    for query in ("Edward Street", "Elizabeth St. & Edward St", "Edward/Elizabeth",
                  "Elizabeth and Edward", "Elizabeth / Edward"):
        assert keys(query) == ["BCC3090", "BCC3095"], query
    assert keys("O’Cōnnell St / Brookes Street") == ["BCC9528"]
    assert keys("Creek Road") == ["BCC6652", "BCC6650"]
    assert not keys("Edward & Creek") and not keys("Ed Street")
    assert not keys("Edward & Edward")
    assert not invoke("--key", "BCC'3090", "--json")["results"]
    info, rows = fixture()
    rows[0]["key"] = "bcc3090"
    invoke("--key", "BCC3090", "--json", replies=[info, rows], expected=6)
    for label, query in (("TEMP REMOVED - Gotha / Wickham", "Wickham & Gotha"),
                         ("TEMP - Beams / Carselgrove", "Carselgrove and Beams"),
                         ("College / Normanby 5ways 2 [VMS]", "Normanby / College"),
                         ("Vic Bridge / William FIXED [TEMP]", "William St & Vic Bridge")):
        assert cli.street_matches(query, label), label
    assert invoke("--street", "Lytton", "--street", "Creek", "--json")["meta"]["matched"] == 1
    info, rows = fixture()
    rows[-1]["street_name"] = "Wynnum/Creek"
    rows[0]["street_name"] = "Adelaide St Pedestrian"
    assert invoke("--street", "Adelaide Street", "--json", replies=[info, rows])["meta"]["matched"] == 1
    assert invoke("--street", "Creek / Wynnum", "--json", replies=[info, rows])["meta"]["matched"] == 1
    data = invoke("--street", "Edward St", "--key", "bcc3090", "--format", "geojson")
    assert [r["properties"]["key"] for r in data["features"]] == ["BCC3090"]
    assert not invoke("--key", "BCC309", "--json")["results"]
    invoke("--key", " ’ ", "--json", expected=2)


def check_failures():
    assert invoke("--street", "unlikely no match", "--json")["results"] == []
    invoke("--suburb", "Unknown", "--json", expected=2)
    invoke("--street", "  ", "--json", expected=2)
    invoke("--bbox", "nan,0,1,1", "--format=geojson", expected=2)
    info, rows = fixture()
    invoke("--json", expected=6, replies=[info, rows[:-1]])
    invoke("--json", expected=6, replies=[info, [{}] * len(rows)])
    invoke("--json", expected=6, replies=[{}, rows])
    rows[0]["geolocation"]["lat"] = 153
    rows[3] = rows[4]
    data = invoke("--json", replies=[info, rows])
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 3
    assert "BCC9528" in data["meta"]["skipped"][0] and len(data["results"]) == 2
    info, rows = fixture()
    meta, _ = cli.parse_register(info, rows, date(2027, 1, 2))
    assert meta["partial"] and meta["overdue"]
    info["metas"]["custom"]["last-updated-custom"] = "2027-01-03"
    invoke("--json", expected=6, replies=[info, rows])
    invoke("--json", expected=5, replies=[cli.nzfetch.FetchError("timeout")])
    invoke("--json", expected=4, replies=[cli.nzfetch.Blocked("blocked")])
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke("--json", expected=4, replies=[limited])["error"]["retry_after"] == "120"


def check_empty():
    info, rows = fixture()
    info["metas"]["default"]["records_count"] = 0
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli, "fetch", side_effect=[info, empty]):
            assert cli.main(["search", "--suburb", "Unknown"] + flags) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "listed" in out.getvalue()
    info, rows = fixture()
    rows[0] = {}
    invoke("--street", "unlikely no match", "--json", expected=6, replies=[info, rows])


def check_redirects():
    from unittest import TestCase

    url = cli.API + "/exports/json"
    body = (Path(__file__).parents[1] / "tests/fixtures/empty.json").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as get:
        get.return_value = body, "application/json", url + "/"
        assert cli.fetch(url) == json.loads(body)
        get.return_value = body, "application/json", cli.API
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch(url)


if __name__ == "__main__":
    check_streets()
    check_redirects()
    check_empty()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixture()
        check_failures()
        result["checks"].extend(["register", "filters", "geojson", "partial", "errors"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
