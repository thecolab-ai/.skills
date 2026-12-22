#!/usr/bin/env python3
"""Repository contract plus offline checks against trimmed council responses."""
import copy
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR.parents[1] / "lib"))

import cli  # noqa: E402
import plans  # noqa: E402
from contract_test import run_contract_test  # noqa: E402

CASES = json.loads((SKILL_DIR / "tests" / "fixtures" / "council-responses.json").read_text(encoding="utf-8"))


def run(argv, responses=None, error=None):
    """Run the CLI with the network replaced. Returns (exit code, payload, requests made)."""
    asked = []

    def fetch_json(url, data=None, **kwargs):
        asked.append((url, data))
        assert url.split("/")[2] in kwargs["allowed_hosts"]
        if error:
            raise error
        found = (responses or {}).get(url.split("?")[0])
        if found is None:
            raise cli.nzfetch.FetchError(f"HTTP 404 from {url}")
        return copy.deepcopy(found)

    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", fetch_json), redirect_stdout(out), redirect_stderr(err):
        code = cli.main([*argv, "--json"])
    assert not err.getvalue(), err.getvalue()
    return code, json.loads(out.getvalue()), asked


def case(name, change=None):
    responses = copy.deepcopy(CASES[name]["responses"])
    if change:
        change(responses)
    return run(CASES[name]["argv"], responses)


def only(responses, ending):
    return next(value for url, value in responses.items() if url.endswith(ending))


def zone_checks():
    code, data, _ = case("auckland_zone")
    row, meta = data["results"][0], data["meta"]
    assert code == 0 and row["covered"] and row["result"] == "zone_found", data
    assert row["zones"] == [
        {
            "zone": "Residential - Single House Zone",
            "code": None,
            "group": "Residential",
            "status": "Operative",
            "link": "https://unitaryplanmaps.aucklandcouncil.govt.nz/upviewer/",
        }
    ], row["zones"]
    assert meta["latest_data"] == "2026-12-18" and meta["licence"] == "CC BY 4.0"
    assert cli.LABEL_ONLY in meta["warnings"]

    code, data, _ = case("wellington_zone")
    zone = data["results"][0]["zones"][0]
    assert (zone["zone"], zone["code"], zone["status"]) == ("Example Centre Zone", "ECZ", "Proposed"), zone
    assert "licence" not in data["meta"] and "No open licence" in data["results"][0]["plan"]["terms"]
    assert any("doesn't give the date" in w for w in data["meta"]["warnings"])

    code, data, _ = case("tekapo_zone")
    assert [z["zone"] for z in data["results"][0]["zones"]] == ["Lake Tekapo Precinct", "Town Centre"], data
    assert any("2 zones at this point" in w for w in data["meta"]["warnings"])
    code, data, _ = case("rotorua_zone")
    warnings = " ".join(data["meta"]["warnings"])
    assert "road or transport" in warnings and "last edited this layer on 2024-08-19" in warnings, warnings
    print("[PASS] fixture zones carry the council's name, plan status, link and data date")

    # The Canterbury layer still holds zones from plans that newer ones have partly replaced.
    code, data, _ = case("selwyn_zone")
    row = data["results"][0]
    assert row["zones"][0]["zone"] == "Living 1" and row["zones"][0]["status"] == "earlier operative plan, partly replaced", row
    assert any("newer partially operative plan" in w for w in data["meta"]["warnings"])
    print("[PASS] fixture an older plan is never presented as the current one")


def coverage_checks():
    code, data, asked = case("hamilton_zone")
    row = data["results"][0]
    assert code == 0 and row["result"] == "not_covered" and row["council"] == "Hamilton City" and "zones" not in row, data
    assert len(asked) == 1 and "says nothing about the land's zone" in data["meta"]["warnings"][0]

    def sea(responses):
        only(responses, "Territorial_Authority_2026/FeatureServer/0/query")["features"] = []

    code, data, _ = case("hamilton_zone", sea)
    assert data["results"][0]["result"] == "not_covered" and data["results"][0]["council"] is None

    def gap(responses):
        only(responses, "Unitary_Plan_Base_Zone/FeatureServer/0/query")["features"] = []

    code, data, _ = case("auckland_zone", gap)
    assert code == 0 and data["results"][0]["result"] == "no_zone_at_point" and data["results"][0]["zones"] == []
    assert any("doesn't mean the land has no zone" in w for w in data["meta"]["warnings"])
    code, data, asked = run(["councils"])
    assert code == 0 and not asked and {r["area"] for r in data["results"]} == {
        "Auckland", "Wellington", "Canterbury", "New Plymouth", "Palmerston North", "Taupō", "Rotorua", "Waipā",
    }
    assert len(data["results"]) == 17
    print("[PASS] fixture not covered, no zone here and outside every council are different answers")


def overlay_checks():
    code, data, _ = case("wellington_overlays")
    row = data["results"][0]
    assert code == 0 and row["complete"], data
    assert [(o["name"], o["reference"], o["status"]) for o in row["overlays"]] == [
        ("Example designation", "EX1", "Operative"),
        ("Example noise area", None, "Operative"),
        ("Example appeal topic", None, None),
    ], row["overlays"]
    assert "A Person" not in json.dumps(data) and "Private Street" not in json.dumps(data)

    code, data, asked = case("new_plymouth_overlays")
    row = data["results"][0]
    assert {o["overlay"] for o in row["overlays"]} == {"Coastal Environment", "Noise Control Boundary", "Precinct"}, row
    # The council's service rejects location queries on this one layer.
    assert not row["complete"] and [f["overlay"] for f in row["failed"]] == ["Outstanding Natural Feature and Landscape"]
    assert any(w.startswith("Partial: 1 of 33") for w in data["meta"]["warnings"])
    sent = " ".join(url + (body or b"").decode() for url, body in asked)
    for private in ("Appellant", "Creator", "Editor", "silent_file", "site_name%22%3A", "ReliefSought"):
        assert private not in sent, private

    def lose(responses):
        del responses[next(url for url in responses if "QualifyingMatters" in url and url.endswith("/query"))]

    code, data, _ = case("waipa_overlays", lose)
    row = data["results"][0]
    assert code == 0 and not row["complete"] and row["overlays"] == [] and row["failed"][0]["overlay"] == "Qualifying Matters", row
    # When no layer can be read, a changed service (6) is not reported as an outage (5).
    for status, wanted in ((400, 6), (500, 5)):
        def refuse(responses, status=status):
            for url in responses:
                if url.endswith("/query") and "Territorial" not in url:
                    responses[url] = {"error": {"code": status, "message": "x"}}

        code, data, _ = case("waipa_overlays", refuse)
        assert code == wanted and data["results"] == [], data
    code, data, _ = case("waipa_overlays")
    assert {o["name"] for o in data["results"][0]["overlays"]} == {
        "Infrastructure Constraint Qualifying Matter Overlay", "Stormwater Constraint Qualifying Matter Overlay",
    }
    code, data, _ = run(["overlays", "--lat", "-38.1378", "--lon", "176.2512"], CASES["rotorua_zone"]["responses"])
    assert data["results"][0]["result"] == "overlays_not_available" and data["results"][0]["overlays"] is None
    print("[PASS] fixture overlays list what was checked, what failed, and no names of people")


def failure_checks():
    base = "Unitary_Plan_Base_Zone/FeatureServer/0"

    def renamed(responses):
        for field in only(responses, base)["fields"]:
            field["name"] = field["name"].replace("VERSIONSTATUS", "STATE")

    def unexplained(responses):
        only(responses, base + "/query")["features"][0]["attributes"]["ZONE"] = 999

    def undecoded(responses):
        for field in only(responses, base)["fields"]:
            field.pop("domain", None)

    def nameless(responses):
        only(responses, base + "/query")["features"][0]["attributes"]["ZONE"] = None

    def shortened(responses):
        only(responses, base + "/query")["exceededTransferLimit"] = True

    def token(responses):
        responses[next(url for url in responses if url.endswith(base))] = {"error": {"code": 499, "message": "Token Required"}}

    def broken(responses):
        responses[next(url for url in responses if url.endswith(base + "/query"))] = {"error": {"code": 400, "message": "Invalid query"}}

    def struggling(responses):
        responses[next(url for url in responses if url.endswith(base + "/query"))] = {"error": {"code": 500, "message": "Try later"}}

    for change, wanted in (
        (renamed, 6), (unexplained, 6), (undecoded, 6), (nameless, 6), (shortened, 6), (token, 4), (broken, 6), (struggling, 5),
    ):
        code, data, _ = case("auckland_zone", change)
        assert code == wanted and data["results"] == [] and data["error"]["code"] == wanted, (change.__name__, data)
    for error, wanted in ((cli.nzfetch.Blocked("HTTP 403"), 4), (cli.nzfetch.FetchError("timed out"), 5)):
        code, data, _ = run(CASES["auckland_zone"]["argv"], error=error)
        assert code == wanted and data["results"] == [], data
    for argv in (
        ["zone", "--lat", "174.7", "--lon", "-36.8"], ["zone", "--lat", "nan", "--lon", "174"], ["zone", "--lat", "-36.8"], ["zone", "--lat", "x", "--lon", "174"],
    ):
        code, data, asked = run(argv)
        assert code == 2 and not asked and data["error"]["type"] == "invalid_input", (argv, data)
    for plan in plans.PLANS.values():
        assert plan["layer"].split("/")[2] in cli.HOSTS and plan["link"].startswith("https://")
        assert plan["status"] or plan["status_field"]
    print("[PASS] fixture changed layers, unknown codes, sign-in walls and bad points stop the command")


if __name__ == "__main__":
    zone_checks()
    coverage_checks()
    overlay_checks()
    failure_checks()
    raise SystemExit(run_contract_test(SKILL_DIR))
