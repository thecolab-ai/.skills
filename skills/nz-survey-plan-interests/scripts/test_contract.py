#!/usr/bin/env python3
"""Offline checks for the survey plan reader."""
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
SAMPLE = json.loads((SKILL / "tests/fixtures/parcels.json").read_text(encoding="utf-8"))


def site(sample=SAMPLE, cap=1000):
    """Answers each layer from the saved rows, paged as the map service does."""
    def fetch(url):
        layer = urlsplit(url).path.split("/")[-2]
        asked = parse_qs(urlsplit(url).query)
        if layer == "5":
            return {"features": [{"attributes": {"issue_date": 1795529226000}}]}
        start = int(asked["resultOffset"][0])
        rows = sample[layer][start:start + cap]
        return {"features": copy.deepcopy(rows), "exceededTransferLimit": len(sample[layer]) > start + cap}
    return fetch


def read(*args, fetch=None):
    with patch.object(cli, "fetch", side_effect=fetch or site()), patch.object(cli.time, "sleep"):
        return cli.run([*args, "--json"])


def code(result):
    return result.get("error", {}).get("code", 0)


def fixtures():
    out = read("plan", "dp577035")
    rows, meta = out["results"], out["meta"]
    # DP 5770351 is a different plan and the loose server test would return it.
    assert [r["appellation"] for r in rows] == ["Area B DP 577035", "Area Z DP 577035", "Area AA DP 577035", "Area D DP 577035"]
    assert rows[2]["plan_match"] == "listed" and "LT 577035/A" in rows[2]["plans"]
    assert rows[0]["plan_match"] == "description only" and rows[1]["plan_match"] == "listed part"
    assert rows[2]["calculated_area_m2"] == 26 and rows[2]["survey_area_m2"] is None and rows[2]["mapped_length_m"] is None
    assert rows[3]["shape"] == "line" and rows[3]["calculated_area_m2"] is None and rows[3]["mapped_length_m"] == 15.7
    assert meta["newest_title_in_service"] == "2026-11-24" and not meta["partial"] and meta["matched"] == 4
    assert "out of date" in meta["notice"]
    assert cli.match_kind("DP 25866", [], "Area B DP 25866/A") == "description only"
    assert not cli.match_kind("DP 25866", [], "Area B DP 258660/A")
    odd = copy.deepcopy(SAMPLE)
    for field in ("statutory_actions", "survey_area", "titles"):
        del odd["1"][0]["attributes"][field]
    out = read("plan", "DP 577035", fetch=site(odd))
    assert len(out["results"]) == 4 and not out["meta"]["partial"]
    assert read("plan", "BAD")["meta"]["licence"] == "CC BY 4.0"
    bare = {"1": [], "2": [], "4": SAMPLE["4"]}
    out = read("plan", "DP 5667", "--district", "Canterbury", fetch=site(bare))
    assert "no lots" in out["meta"]["notice"].lower()
    out = read("plan", "DP 5667", fetch=lambda url: {"features": [], "exceededTransferLimit": True})
    assert code(out) == 6
    assert "Use --district" in meta["notice"]


def main():
    fixtures()
    assert read("plan", "DP 577035", fetch=site(cap=1))["meta"]["matched"] == 4
    out = read("plan", "DP 577035", "--limit", "1")
    assert out["meta"]["partial"] and out["meta"]["matched"] == 4
    assert len(read("plan", "DP 577035", "--district", "otago")["results"]) == 1
    # A known type that this plan does not have is an empty answer; an unknown type is an error.
    out = read("plan", "DP 577035", "--type", "covenant")
    assert code(out) == 0 and out["results"] == [] and "none match" in out["meta"]["notice"]
    for bad in (["--type", "caveat"], ["--district", "Waikato"], ["--limit", "0"]):
        assert code(read("plan", "DP 577035", *bad)) == 2
    for bad in ("414898", "12 Queen Street", "DP 1' OR 1=1 --", "NA12A/34", ""):
        assert code(read("plan", bad)) == 2
    assert cli.plan_reference("ml 1312/3") == "ML 1312/3"
    assert "affected_surveys = 'DP 57'" in cli.predicate("DP 57") and " = " not in cli.predicate("DP 577035")

    # A plan with lots and nothing else on it, and a plan the service does not know.
    bare = {"1": [], "2": [], "4": SAMPLE["4"]}
    out = read("plan", "DP 5667", fetch=site(bare))
    assert code(out) == 0 and out["results"] == [] and not out["meta"]["partial"]
    assert set(out["meta"]["by_land_district"]) == {"Otago", "Southland"}
    with patch.object(cli, "fetch", side_effect=site(bare)), patch.object(cli.time, "sleep"):
        assert_empty_text(cli.main, ["plan", "DP 5667"], "no easement, covenant")
    out = read("plan", "DP 999999", fetch=site(bare))
    assert code(out) == 2 and "very recent plan" in out["error"]["message"]

    # One odd record is named and the rest are kept. All odd is a changed format.
    odd = copy.deepcopy(SAMPLE)
    odd["1"][0]["attributes"]["calc_area"] = "26 m2"
    out = read("plan", "DP 577035", fetch=site(odd))
    assert out["meta"]["partial"] and out["meta"]["skipped"] == ["Area AA DP 577035"] and out["meta"]["matched"] == 3
    for row in odd["1"]:
        row["attributes"].pop("parcel_intent")
    assert code(read("plan", "DP 577035", fetch=site(odd))) == 6
    assert code(read("plan", "DP 577035", fetch=lambda url: {"fields": []})) == 6
    assert code(read("plan", "DP 577035", fetch=lambda url: {"error": {"code": 400, "message": "Failed"}})) == 5

    def blocked(url):
        raise cli.nzfetch.Blocked("HTTP 403")
    assert code(read("plan", "DP 577035", fetch=blocked)) == 4

    def no_titles(url):
        if "/5/" in url:
            raise cli.nzfetch.FetchError("timed out")
        return site()(url)
    assert read("plan", "DP 577035", fetch=no_titles)["meta"]["newest_title_in_service"] is None
    return run_contract_test(SKILL)


if __name__ == "__main__":
    raise SystemExit(main())
