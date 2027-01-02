#!/usr/bin/env python3
"""Offline checks of visa decision counts against trimmed copies of the real tables."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))
import cli  # noqa: E402
import figurenz  # noqa: E402
from contract_test import audit_skill  # noqa: E402
from figurenz_checks import ask, common_checks, listed  # noqa: E402


def counts(*args: str) -> dict:
    return {(r["year"], r["decision"]): r["value"] for r in ask("figures", *args)["results"]}


def check_fixture() -> None:
    # Every title still picks out its own table, and only that one, on the real search page.
    for name, table in cli.TABLES.items():
        assert (figurenz.newest(listed(), table) or {}).get("url_slug") == table.slug, name

    assert counts("--visa", "student", "--nationality", "india") == {(2025, "Approved"): 13299, (2025, "Declined"): 3444}
    assert counts("--visa", "student", "--nationality", "India", "--substream", "fee paying") == {(2025, "Approved"): 9099, (2025, "Declined"): 3159}
    assert counts("--visa", "residence", "--nationality", "India") == {(2025, "Approved"): 10215, (2025, "Declined"): 678}
    assert counts("--visa", "work", "--criteria", "Vietnam Working Holiday") == {(2025, "Approved"): 183, (2025, "Declined"): 18}
    # "Accredited Employer" is a visa of its own, not the older Talent one that also has those words.
    assert counts("--visa", "work", "--criteria", "accredited employer", "--year", "2025") == {(2025, "Approved"): 40041, (2025, "Declined"): 3837}
    assert counts("--visa", "student", "--nationality", "UK", "--decision", "approved", "--from", "2024").keys() == {(2024, "Approved"), (2025, "Approved")}
    everyone = ask("figures", "--visa", "student", "--nationality", "all", "--decision", "declined")["results"]
    assert everyone[0]["nationality"] == "India" and len(everyone) == len({r["nationality"] for r in everyone})
    streams = ask("figures", "--visa", "residence", "--nationality", "India", "--stream", "all")
    assert {r["stream"] for r in streams["results"]} >= {"Family", "Business / Skilled"}
    assert streams["meta"]["source_url"].endswith("/Mr5ttCwFkw4kyUdw") and "multiple of 3" in " ".join(streams["meta"]["notes"])
    assert ask("figures", "--visa", "residence")["results"][0]["substream"]

    # A country name must never slide to another country that contains it.
    assert {r["nationality"] for r in ask("figures", "--visa", "student", "--nationality", "Dominican Republic", "--from", "2016")["results"]} <= {"Dominican Republic"}
    for wrong in (["--visa", "student", "--nationality", "Domin"], ["--visa", "student", "--nationality", "Atlantis"], ["--visa", "visitor"], [],
                  ["--visa", "student", "--criteria", "all"], ["--visa", "work", "--criteria", "all", "--nationality", "India"],
                  ["--visa", "work", "--stream", "Family"], ["--visa", "work", "--criteria", "working holiday"],
                  ["--visa", "residence", "--nationality", "India", "--substream", "Parent"], ["--visa", "student", "--nationality", "India", "--decision", "maybe"]):
        ask("figures", *wrong, expected=2)
    assert "--criteria" in [r["option"] for r in ask("options", "--visa", "work", "--of", "criteria")["results"]]
    common_checks("figures", "--visa", "student", "--nationality", "India", "--decision", "approved", "--year", "2025")


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
