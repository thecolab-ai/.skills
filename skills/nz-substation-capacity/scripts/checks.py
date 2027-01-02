#!/usr/bin/env python3
"""Offline checks on trimmed copies of the real page and file."""
from datetime import date
from unittest import mock

import support
from harness import FIXTURES, check, offline, text, zipped

LIVE_PROBES = (
    (("substation", "Clandeboye"), 2),
    (("list", "--company", "Powerco"), 60),
)
FILE = "EDB_ID_Full_2026-12-v1-csv.gz"
PAGES = {"/information-disclosed-by-electricity-distributors/": (FIXTURES / "index.html").read_bytes(), FILE: zipped("edb.csv")}


def edited(*changes: tuple[str, str]) -> dict:
    return {**PAGES, FILE: zipped("edb.csv", *changes)}


def run() -> None:
    for flags in (("--constrained", "forecast"), ("--min-available", "3")):
        code, data = offline(PAGES, "list", *flags)
        check("missing filter values prevent a complete list", code == 0 and not data["meta"]["complete"])
    code, data = offline(edited(("MVA,14.23,", "kVA,14.23,")), "substation", "Clandeboye 1")
    check("unexpected units are flagged", code == 0 and not data["meta"]["complete"])
    code, data = offline(edited(("NA,No constraint,", "NA,Not stated,")), "companies", "--company", "Alpine")
    check("unrecognised labels are not constraints", code == 0 and data["results"][0]["constrained_now"] == 0 and not data["meta"]["complete"])
    code, data = offline(edited((",2026,", ",2099,")), "list")
    check("future year cannot be current", code == 6 or data["meta"]["latest_data"] != "2099-03-31")
    from pathlib import Path
    guide = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
    check("licence link and exception", "https://www.comcom.govt.nz/using-our-website/copyright/" in guide and "third-party" in guide)
    with mock.patch.object(support, "today", lambda: date(2026, 12, 30)):
        checks()


def checks() -> None:
    code, data = offline(PAGES, "substation", "Clandeboye 1")
    row = data["results"][0]
    check("published figures", code == 0 and len(data["results"]) == 1 and (row["installed_capacity_mva"], row["peak_load_mva"], row["available_now_mva"], row["available_in_5_years_mva"]) == (20, 14.23, 5.77, 3.94), data)
    check("published words", (row["constraint_now"], row["constraint_forecast"], row["constraint_cause"], row["solution_progress"], row["security_class"]) ==
          ("No constraint", "Capacity", "Zone substation transformer", "Planning stage", "N-1"), row)
    check("provenance", data["meta"]["latest_data"] == "2026-03-31" and data["meta"]["file_release"] == "2026.12.v1" and "warnings" not in data["meta"], data["meta"])
    code, data = offline(PAGES, "substation", "clandeboye zone substation")
    check("part of a name finds both", [r["substation"][:12] for r in data["results"]] == ["Clandeboye 1", "Clandeboye 2"], data)
    code, data = offline(PAGES, "substation", "FERNHILL")
    check("one name, two companies", [r["company"] for r in data["results"]] == ["Aurora Energy", "Unison Networks"], data)
    code, data = offline(PAGES, "substation", "fernhill", "--company", "unison")
    check("company filter", len(data["results"]) == 1 and data["results"][0]["available_in_5_years_mva"] == 2.9, data)
    code, data = offline(PAGES, "substation", "Clandeboye 1", "--year", "2025")
    check("an earlier year", code == 0 and data["results"][0]["disclosure_year"] == 2025 and data["meta"]["latest_data"] == "2025-03-31", data)

    code, data = offline(PAGES, "list")
    names = [r["substation"] for r in data["results"]]
    check("each company's newest year", len(names) == 10 and "Only older figures are published for Nelson Electricity (2025), Vector Lines (2025)." in data["meta"]["warnings"], data)
    row = next(r for r in data["results"] if r["substation"].startswith("Forrest"))
    check("a figure not given is null, not zero", row["available_now_mva"] is None, row)
    row = next(r for r in data["results"] if r["substation"] == "Woodford")
    check("a remark in place of a figure is ignored", isinstance(row["available_now_mva"], (int, float)), row)
    code, data = offline(PAGES, "list", "--company", "Powerco", "--constrained", "now")
    check("constrained now", [(r["substation"], r["constraint_now"], r["available_now_mva"]) for r in data["results"]] == [("Inglewood", "Security", 0), ("Katikati", "Capacity", 0)], data)
    code, data = offline(PAGES, "list", "--company", "Alpine", "--constrained", "now")
    check("no constraint now is an empty answer", code == 0 and data["results"] == [] and data["meta"]["complete"], data)
    code, data = offline(PAGES, "list", "--constrained", "forecast")
    check("an unfilled choice is left out and named", "Earnscleugh" in str(data["meta"]["warnings"]) and all(r["substation"] != "Earnscleugh" for r in data["results"]), data)
    code, data = offline(PAGES, "list", "--min-available", "3")
    check("smallest capacity", {r["substation"] for r in data["results"]} >= {"Clandeboye 1 (CD1)", "Fernhill"} and "Forrest Road" in str(data["meta"]["warnings"]) and
          all(r["available_now_mva"] >= 3 for r in data["results"]), data)
    code, data = offline(PAGES, "list", "--limit", "2")
    check("a cut list says so", data["meta"]["returned"] == 2 and data["meta"]["total"] == 10 and not data["meta"]["complete"], data["meta"])
    code, data = offline(PAGES, "companies", "--company", "Alpine")
    check("companies", data["results"] == [{"company": "Alpine Energy", "disclosure_year": 2026, "substations": 2, "constrained_now": 0, "constraint_forecast": 2, "not_stated": 0}], data)

    code, data = offline(edited(("NA,No constraint,", "NA,Security,")), "substation", "Clandeboye 1")
    check("a constraint that does not fit the figure is flagged", "DOUBTFUL" in str(data["meta"]["warnings"]), data["meta"])

    for bad, words in ((("substation", "Clandboye 1"), "Clandeboye 1"), (("substation", "12 Queen Street"), "addresses cannot be searched"), (("list", "--company", "Genesis"), "Powerco"),
                       (("list", "--year", "2024"), "2025, 2026"), (("list", "--min-available", "lots"), "MVA"), (("substation", " "), "")):
        code, data = offline(PAGES, *bad)
        check(f"refuses {' '.join(bad)}", code == 2 and words in data["error"]["message"], data)

    code, data = offline(edited(("MVA,14.23,", "MVA,n/a?,")), "substation", "Clandeboye 1")
    check("one unreadable figure is named and the rest returned", code == 0 and data["results"][0]["peak_load_mva"] is None and data["results"][0]["available_now_mva"] == 5.77 and
          data["meta"]["skipped_records"] == 1 and not data["meta"]["complete"], data)
    code, data = offline(edited(("Forecast constraint type", "Forecast constraint kind")), "list")
    check("a renamed measure is an error", code == 6 and "constraint_forecast" in data["error"]["message"], data)
    code, data = offline(edited(("Existing Zone Substation", "Zone Substation")), "list")
    check("a renamed table is an error, not an empty answer", code == 6, data)
    code, data = offline(edited(("text_input", "remark")), "list")
    check("a renamed column is an error", code == 6 and "text_input" in data["error"]["message"], data)
    code, data = offline({**PAGES, FILE: PAGES[FILE][:-40]}, "list")
    check("a cut-off file is an error", code == 6 and "gzipped" in data["error"]["message"], data)
    code, data = offline({**PAGES, FILE: support.SkillError(4, "network error: blocked")}, "list")
    check("a block is reported", code == 4 and data["error"]["type"] == "blocked", data)
    with mock.patch.object(support, "today", lambda: date(2028, 1, 1)):
        code, data = offline(PAGES, "list")
    check("old figures are flagged", "STALE" in str(data["meta"]["warnings"]), data["meta"])
    check("plain text", "Alpine Energy | Clandeboye 1 (CD1) | 14.23 | 20 | 5.77 | 3.94 | No constraint | Capacity" in text(PAGES, "substation", "Clandeboye"))


if __name__ == "__main__":
    run()
