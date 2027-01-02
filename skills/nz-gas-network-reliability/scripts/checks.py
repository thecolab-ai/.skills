#!/usr/bin/env python3
"""Offline checks on trimmed copies of the real page and files."""
import gzip
from datetime import date
from unittest import mock

import support
from harness import FIXTURES, check, offline, text, zipped

LIVE_PROBES = (
    (("interruptions",), 4),
    (("emergencies", "--region", "Taranaki", "--all-years"), 13),
    (("transmission",), 15),
)
PAGES = {
    "/information-disclosed-by-gas-pipeline-businesses/": (FIXTURES / "index.html").read_bytes(),
    "GDB_ID_Full_2026.11.v1.csv.gz": zipped("gdb.csv"),
    "GTB_ID_Full_2026.11.v1.csv.gz": zipped("gtb.csv"),
}


def edited(*changes: tuple[str, str]) -> dict:
    return {**PAGES, "GDB_ID_Full_2026.11.v1.csv.gz": zipped("gdb.csv", *changes)}


def run() -> None:
    code, data = offline(PAGES, "outages", "--company", "Vector", "--region", "Taranaki")
    check("different company is not a renamed region", code == 0 and not data["results"] and "other years only" not in str(data["meta"]["warnings"]))
    code, data = offline(edited(("3 hours (%),2024-10-01,2025-09-30,proportion,1,", "3 hours (%),2024-10-01,2025-09-30,proportion,NA,")), "emergencies", "--region", "Taranaki")
    check("a missing share is not zero", code == 0 and "DOUBTFUL" not in str(data["meta"].get("warnings")))
    code, data = offline(edited(("2025-09-30,hours,0.704722", "2025-09-30,minutes,0.704722")), "emergencies", "--region", "Taranaki")
    check("minutes are not hours", code == 0 and data["results"][0]["average_response_hours"] is None and not data["meta"]["complete"])
    code, data = offline(edited(("2025-09-30,hours,0.704722", "soon,hours,0.704722")), "emergencies", "--region", "Taranaki")
    check("one bad date leaves the rest readable", code == 0 and not data["meta"]["complete"])
    check("unrecognised company is not First Gas", offline(PAGES, "interruptions", "--company", "First Gas unknown")[0] == 2)
    from pathlib import Path
    guide = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
    check("licence link and exception", "https://www.comcom.govt.nz/using-our-website/copyright/" in guide and "third-party" in guide)
    with mock.patch.object(support, "today", lambda: date(2026, 12, 30)):
        checks()


def checks() -> None:
    code, data = offline(PAGES, "interruptions")
    totals = {r["company"]: r["total"] for r in data["results"]}
    check("published totals, without the half networks", code == 0 and totals == {"First Gas Distribution": 257, "GasNet": 216, "Powerco": 481, "Vector Distribution": 703}, data)
    row = next(r for r in data["results"] if r["company"] == "Powerco")
    check("classes", (row["planned_on_network"], row["unplanned_on_network"], row["unplanned_third_party_damage"]) == (223, 141, 117) and row["period_end"] == "2025-09-30", row)
    check("provenance", data["meta"]["latest_data"] == "2025-09-30" and data["meta"]["file_release"] == "2026.11.v1" and data["meta"]["complete"], data["meta"])
    for name in ("Firstgas", "first gas"):
        code, data = offline(PAGES, "interruptions", "--company", name)
        check(f"company name {name}", [r["total"] for r in data["results"]] == [257], data)
    code, data = offline(PAGES, "interruptions", "--company", "vector")
    check("dates follow the company", data["meta"]["latest_data"] == "2025-06-30", data["meta"])

    code, data = offline(PAGES, "outages", "--region", "manawatu")
    check("outages by region", [(r["unplanned_outage_events"], r["of_which_third_party_damage"]) for r in data["results"]] == [(1, 1)], data)
    code, data = offline(PAGES, "outages", "--region", "Taranaki")
    check("no outages is a zero, not a gap", code == 0 and data["results"][0]["unplanned_outage_events"] == 0, data)
    code, data = offline(PAGES, "outages", "--region", "Auckland Region")
    check("a region name from another year is explained", code == 0 and data["results"] == [] and "other years only" in str(data["meta"]["warnings"]), data)

    code, data = offline(PAGES, "emergencies", "--region", "Taranaki")
    row = data["results"][0]
    check("emergency response", (row["emergencies"], row["within_1_hour_percent"], row["within_3_hours_percent"], row["average_response_hours"]) == (6, 83.333, 100, 0.705), row)
    code, data = offline(PAGES, "emergencies", "--region", "hawkes bay", "--year", "2015")
    row = data["results"][0]
    check("no emergencies means no response time", row["emergencies"] == 0 and row["average_response_hours"] is None and row["within_1_hour_percent"] is None, row)
    code, data = offline(PAGES, "emergencies", "--company", "GasNet", "--year", "2013")
    check("impossible shares are flagged", "DOUBTFUL" in str(data["meta"]["warnings"]), data)
    code, data = offline(PAGES, "leaks", "--region", "hutt")
    row = data["results"][0]
    check("leak rates", (row["public_reported_gas_escapes_per_1000_km"], row["leaks_found_by_survey_per_1000_km"], row["poor_pressure_events"]) == (153.644, 36.716, 0), row)
    code, data = offline(PAGES, "leaks", "--company", "GasNet", "--year", "2013")
    check("a rate in an unclear unit is left blank and explained", data["results"][0]["third_party_damage_per_1000_km"] is None and "unclear" in str(data["meta"]["warnings"]), data)
    code, data = offline(edited(("Leaks detected,Vector network", "Leaks detected,Vector Network")), "leaks", "--company", "vector")
    check("spellings of one region are joined", len(data["results"]) == 1 and data["results"][0]["leaks_found_by_survey_per_1000_km"] == 2.99, data)
    code, data = offline(PAGES, "service", "--company", "Powerco")
    check("service", data["results"][0]["emergency_calls_answered_in_30_seconds_percent"] == 92.43 and data["results"][0]["complaints_per_1000_customers"] == 0.4786, data)

    code, data = offline(PAGES, "transmission")
    found = {r["measure"]: r["value"] for r in data["results"]}
    check("transmission", code == 0 and {r["disclosure_year"] for r in data["results"]} == {2025} and found["Service incidents and emergencies: Number of incidents"] == 380 and
          found["Number of interruption or curtailment events: Total"] == 4, data)
    check("listed events keep their wording and hours", sum(r["event"] is not None and r["unit"] == "hours" for r in data["results"]) == 4, data)
    check("former owners are not shown as current", all(r["company"] == "First Gas Transmission" for r in data["results"]) and "warnings" not in data["meta"], data["meta"])
    code, data = offline(PAGES, "transmission", "--all-years", "--limit", "3")
    check("a cut list says so", data["meta"]["returned"] == 3 < data["meta"]["total"] and not data["meta"]["complete"], data["meta"])

    for bad, words in ((("interruptions", "--company", "Genesis"), "Powerco"), (("leaks", "--region", "Otago"), "Taranaki"), (("leaks", "--year", "2030"), "run from"),
                       (("leaks", "--year", "2025", "--all-years"), "not both"), (("service", "--limit", "x"), "whole number"), (("outages", "--region", ""), "empty")):
        code, data = offline(PAGES, *bad)
        check(f"refuses {' '.join(bad)}", code == 2 and words in data["error"]["message"], data)

    code, data = offline(edited(("No.,481,", "No.,lots,")), "interruptions")
    check("one unreadable figure is named and the rest returned", code == 0 and len(data["results"]) == 4 and data["meta"]["skipped_records"] == 1 and
          "Powerco 2025" in str(data["meta"]["warnings"]) and not data["meta"]["complete"], data)
    code, data = offline(edited(("Class C (", "Class U (")), "interruptions")
    check("a renamed class is an error", code == 6 and "unplanned_on_network" in data["error"]["message"], data)
    code, data = offline(edited(("Interruptions by class", "Interruptions by type")), "interruptions")
    check("a renamed table is an error, not an empty answer", code == 6, data)
    code, data = offline(edited(("PERIOD_ENDING", "PERIOD_END")), "leaks")
    check("a renamed column is an error", code == 6 and "PERIOD_ENDING" in data["error"]["message"], data)
    code, data = offline({**PAGES, "GDB_ID_Full_2026.11.v1.csv.gz": PAGES["GDB_ID_Full_2026.11.v1.csv.gz"][:900]}, "leaks")
    check("a cut-off file is an error", code == 6 and "gzipped" in data["error"]["message"], data)
    code, data = offline({**PAGES, "GDB_ID_Full_2026.11.v1.csv.gz": gzip.compress(b"")}, "leaks")
    check("an empty file is an error", code == 6, data)
    code, data = offline({**PAGES, "GDB_ID_Full_2026.11.v1.csv.gz": support.SkillError(4, "network error: blocked")}, "leaks")
    check("a block is reported", code == 4 and data["error"]["type"] == "blocked", data)
    with mock.patch.object(support, "today", lambda: date(2028, 12, 1)):
        code, data = offline(PAGES, "interruptions")
    check("old figures are flagged", "STALE" in str(data["meta"]["warnings"]), data["meta"])
    check("plain text", "Powerco | 2025 | 0 | 223" in text(PAGES, "interruptions"))


if __name__ == "__main__":
    run()
