#!/usr/bin/env python3
"""Offline checks of the openings and closures against trimmed copies of the two real tables."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))
from contract_test import audit_skill  # noqa: E402
from figurenz_checks import ask, common_checks  # noqa: E402


def counts(*args: str) -> dict:
    return {r["event"]: r["value"] for r in ask("figures", *args)["results"]}


def check_fixture() -> None:
    reply = ask("figures", "--area", "Timaru")
    assert counts("--area", "Timaru") == {"Birth": 516, "Death": 519}
    assert reply["results"][0]["period"] == "year ended February 2025" and reply["meta"]["latest_data"] == "2025-02-28"
    assert reply["meta"]["defaults_used"] == {"industry": "Total all industries", "measure": "Geographic Units"}
    for name in ("timaru district", "Timaru"):
        assert counts("--area", name, "--industry", "retail", "--event", "closures") == {"Death": 39}, name
    assert counts("--area", "Timaru", "--industry", "Q") == {"Birth": 18, "Death": 18}
    assert counts("--area", "Timaru", "--industry", "cafes and restaurants", "--event", "openings") == {"Birth": 33}
    every = ask("figures", "--area", "Timaru", "--industry", "all", "--event", "openings")["results"]
    assert len(every) == 19 and every[0]["industry"] == "Total all industries"
    # The table has no line for mining in Timaru in 2025. That is a missing figure, not a zero.
    none = ask("figures", "--area", "Timaru", "--industry", "mining", "--event", "openings")
    assert none["results"] == [] and none["meta"]["empty_reason"]
    # Nothing opened: the source prints a real zero here.
    assert counts("--area", "Timaru", "--industry", "information media", "--event", "openings") == {"Birth": 0}
    assert ask("figures", "--area", "Timaru", "--measure", "employees")["results"][0]["unit"] == "Number of employees"
    # Without a place: the published national figure, the same in both tables.
    national = ask("figures")
    assert {r["area"] for r in national["results"]} == {"New Zealand"} and len(national["results"]) == 2
    assert counts() == counts("--region", "New Zealand")
    region = ask("figures", "--region", "manawatu whanganui")
    assert region["results"][0]["region"] == "Manawatū-Whanganui" and region["meta"]["source_url"].endswith("/OWBRpnm0Fj6WD6Yn")
    # Waikato is a district and a region. The two are never mixed up.
    assert counts("--area", "Waikato") != counts("--region", "Waikato")
    for wrong in (["--area", "Temuka"], ["--area", "Timaru", "--region", "Canterbury"], ["--region", "Timaru"], ["--industry", "services"],
                  ["--event", "sold"], ["--area", "Hutt"]):
        ask("figures", *wrong, expected=2)
    assert "--region" in [r["option"] for r in ask("options", "--regions")["results"]]
    common_checks("figures", "--area", "Timaru", "--event", "openings", "--year", "2025")


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
