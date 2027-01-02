#!/usr/bin/env python3
"""Offline checks for the land access cases reader."""
import copy
import json
import sys
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import cli

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import assert_empty_text, run_contract_test  # noqa: E402

SKILL = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((SKILL / "tests/fixtures/cases.json").read_text(encoding="utf-8"))


def site(sample=SAMPLE, cap=2000):
    def fetch(url):
        layer = urlsplit(url).path.split("/")[-2]
        start = int(parse_qs(urlsplit(url).query)["resultOffset"][0])
        return {"features": copy.deepcopy(sample[layer][start:start + cap]), "exceededTransferLimit": len(sample[layer]) > start + cap}
    return fetch


def read(*args, fetch=None):
    with patch.object(cli, "fetch", side_effect=fetch or site()), patch.object(cli.time, "sleep"):
        return cli.run(["cases", *args])


def code(result):
    return result.get("error", {}).get("code", 0)


def fixtures():
    out = read()
    rows = {r["case_id"]: r for r in out["results"]}
    assert len(rows) == 7 and not out["meta"]["partial"] and out["meta"]["latest_data"] == "2026-06-03"
    assert out["results"][0]["case_id"] == 19350 and rows[19350]["opened"] == "2026-05-15"
    assert rows[2033]["oio_consent_numbers"] == ["201510011"] and rows[2033]["tenure_review_name"] is None
    assert rows[5999]["tenure_review_name"] == "Dunstan Downs Tenure Review" and rows[5999]["oio_consent_numbers"] == []
    assert rows[7080]["destinations"][0] == "To/along areas of scenic/recreational value" and len(rows[7080]["destinations"]) == 2
    assert "no closing date" in rows[6620]["note"] and "before the opening" in rows[62]["note"]
    empty = read("--kind", "road-stopping", fetch=lambda url: {"count": 0} if "returnCountOnly" in url else {"features": []})
    assert code(empty) == 0 and not empty["results"] and not empty["meta"]["partial"]
    assert "Only closed" not in empty["meta"]["notice"] and "latest_data" not in empty["meta"]
    assert code(read(fetch=lambda url: {"count": 1} if "returnCountOnly" in url else {"features": []})) == 6
    optional = copy.deepcopy(SAMPLE)
    del optional["3"][0]["attributes"]["Access_Use"]
    assert len(read(fetch=site(optional))["results"]) == 7
    optional["3"][0]["attributes"]["Date__Opened"] = 10 ** 30
    assert read(fetch=site(optional))["meta"]["partial"]
    with patch.object(cli, "distance_km", return_value=30.04):
        assert read("--near", "-44.7,169.1", "--radius-km", "30")["results"] == []
    assert read("--kind", "unknown")["meta"]["licence"] == "CC BY 4.0"
    assert "confidential" not in json.dumps(out)


def main():
    fixtures()
    assert len(read(fetch=site(cap=1))["results"]) == 7
    out = read("--near", "-44.7,169.1", "--radius-km", "30")
    assert [r["case_id"] for r in out["results"]] == [7080] and 8 < out["results"][0]["distance_km"] < 10
    assert [r["case_id"] for r in read("--case-status", "active")["results"]] == [19068]
    assert [r["case_id"] for r in read("--oio-consent", "201510011")["results"]] == [2033]
    assert [r["case_id"] for r in read("--opened-from", "2025-01-01", "--opened-to", "2025-12-31")["results"]] == [19068]
    assert [r["case_id"] for r in read("--bbox", "169,-45,170,-44", "--kind", "tenure-review")["results"]] == [5999, 62]
    geo = read("--format", "geojson", "--kind", "oio")
    assert geo["type"] == "FeatureCollection" and geo["features"][0]["geometry"]["coordinates"][0] > 160
    out = read("--limit", "2")
    assert out["meta"]["partial"] and out["meta"]["matched"] == 7 and out["meta"]["returned"] == 2

    out = read("--bbox", "174,-36.9,174.1,-36.8")
    assert code(out) == 0 and out["results"] == [] and not out["meta"]["partial"]
    with patch.object(cli, "fetch", side_effect=site()), patch.object(cli.time, "sleep"):
        assert_empty_text(cli.main, ["cases", "--near", "-36.8,174.7"], "No case matches here")
    for bad in (["--near", "169.1,-44.7"], ["--radius-km", "5"], ["--kind", "grants"], ["--case-status", "open"], ["--oio-consent", "12"],
                ["--near", "-44.7,169.1", "--bbox", "169,-45,170,-44"], ["--opened-from", "2025-02-30"],
                ["--opened-from", "2026-01-01", "--opened-to", "2025-01-01"], ["--bbox", "170,-44,169,-45"]):
        assert code(read(*bad)) == 2, bad

    odd = copy.deepcopy(SAMPLE)
    odd["3"][0]["geometry"] = None
    out = read(fetch=site(odd))
    assert out["meta"]["partial"] and out["meta"]["skipped"][0]["case_id"] == 2033 and out["meta"]["matched"] == 6
    odd["4"] = []
    assert code(read(fetch=site(odd))) == 6
    assert code(read(fetch=lambda url: {"layers": []})) == 6
    assert code(read(fetch=lambda url: {"error": {"code": 500, "message": "Failed"}})) == 5

    assert code(read(fetch=cli.nzfetch.UnexpectedReply("HTTP 404"))) == 6

    def blocked(url):
        raise cli.nzfetch.Blocked("HTTP 403")
    assert code(read(fetch=blocked)) == 4
    return run_contract_test(SKILL)


if __name__ == "__main__":
    raise SystemExit(main())
