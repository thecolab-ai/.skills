#!/usr/bin/env python3
"""Offline checks of the service activity figures against a trimmed copy of the real table."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))
from contract_test import audit_skill  # noqa: E402
from figurenz_checks import ask, common_checks  # noqa: E402


def values(*args: str) -> list:
    return [row["value"] for row in ask("figures", *args)["results"]]


def check_fixture() -> None:
    reply = ask("figures")
    assert [r["value"] for r in reply["results"]] == [4234952, 2366151, 970758, 184707, 145361]
    assert {(r["team"], r["provider"]) for r in reply["results"]} == {("Total", "Total")}
    assert reply["meta"]["latest_data"] == "2025-06-30" and reply["meta"]["defaults_used"] == {"team": "Total", "provider": "Total"}
    assert "general practitioners" in reply["meta"]["provider_notes"]["exclusions"]
    for name, value in (("people", 184707), ("people face to face", 145361), ("contacts", 4234952), ("face-to-face contacts", 2366151), ("bed nights", 970758)):
        assert values("--measure", name) == [value], name
    assert values("--team", "inpatient", "--measure", "people") == [9070] and values("--team", "Inpatient Team", "--measure", "bed nights") == [282935]
    assert values("--team", "residential", "--provider", "ngo", "--measure", "bed nights") == [410778]
    assert len(values("--measure", "people", "--from", "2024")) == 2
    teams = ask("figures", "--team", "all", "--measure", "people")["results"]
    assert teams[0]["team"] == "Total" and sum(r["value"] for r in teams[1:]) > teams[0]["value"]
    for wrong in (["--team", "surgical"], ["--team", "team"], ["--provider", "Waikato"], ["--measure", "waiting time"]):
        ask("figures", *wrong, expected=2)
    common_checks("figures", "--measure", "people", "--year", "2025")


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
