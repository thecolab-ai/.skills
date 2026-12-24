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


if __name__ == "__main__":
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
