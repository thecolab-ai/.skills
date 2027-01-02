#!/usr/bin/env python3
"""Offline checks on trimmed copies of the real page and file."""
import gzip
from datetime import date
from unittest import mock

import support
from harness import FIXTURES, check, offline, text, zipped

LIVE_PROBES = (
    (("asset", "HEN-MPE-1", "--all-years"), 10),
    (("national",), 5),
)
FILE = "Transpower_ID_Full_2026.06.v1.csv.gz"
PAGES = {"/information-disclosed-by-transpower/": (FIXTURES / "index.html").read_bytes(), FILE: zipped("transpower.csv")}


def edited(*changes: tuple[str, str]) -> dict:
    return {**PAGES, FILE: zipped("transpower.csv", *changes)}


def run() -> None:
    momentary = edited(("Number Unplanned Interruptions,CCT - 110,HEN-MPE-1,2025,NA,No.,1", "Number Unplanned Interruptions,CCT - 110,HEN-MPE-1,2025,NA,No.,0"))
    code, data = offline(momentary, "list", "--interrupted")
    check("include interruptions under one minute", code == 0 and "HEN-MPE-1" in {r["equipment"] for r in data["results"]})
    code, data = offline(edited(("MWh,2.43", "kWh,2.43")), "asset", "HEN-MPE-1")
    check("different energy units are not MWh", code == 0 and data["results"][0]["unplanned_unserved_mwh"] is None and not data["meta"]["complete"])
    code, data = offline(edited(("2025,76,SCHEDULE G5", "10000,76,SCHEDULE G5")), "asset", "HEN-MPE-2")
    check("bad year cannot hide other assets", code == 0 and data["results"][0]["disclosure_year"] == 2025 and not data["meta"]["complete"])
    from pathlib import Path
    guide = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
    check("licence link and exception", "https://www.comcom.govt.nz/using-our-website/copyright/" in guide and "third-party" in guide)
    with mock.patch.object(support, "today", lambda: date(2026, 12, 30)):
        checks()


def checks() -> None:
    code, data = offline(PAGES, "asset", "hen-mpe-1")
    row = data["results"][0]
    check("one circuit, newest year", code == 0 and len(data["results"]) == 1 and row["disclosure_year"] == 2025, data)
    check("published figures", (row["unplanned_interruptions"], row["planned_interruptions"], row["unplanned_unserved_mwh"], row["interruptions_under_1_minute"],
                                row["outages_under_1_minute"], row["planned_unavailability_percent"]) == (1, 0, 2.43, 1, 4, 21.82), row)
    check("provenance", data["meta"]["latest_data"] == "2025-06-30" and data["meta"]["file_release"] == "2026.06.v1" and data["meta"]["complete"], data["meta"])
    for query in ("HEN MPE", "MPE-HEN", "HEN-MPE"):
        code, data = offline(PAGES, "asset", query)
        check(f"parts of a code: {query}", {r["equipment"] for r in data["results"]} == {"HEN-MPE-1", "HEN-MPE-2"}, data)
    code, data = offline(PAGES, "asset", "hvdc pole 2", "--year", "2024")
    check("codes match however they are spaced", code == 0 and [r["equipment"] for r in data["results"]] == ["HVDC-POLE2"], data)
    code, data = offline(PAGES, "asset", "HAY-SC2", "--all-years")
    old = next(r for r in data["results"] if r["disclosure_year"] == 2019)
    check("two different figures are left blank and named", old["planned_unavailability_percent"] is None and old["unplanned_interruptions"] == 0 and
          "0.08 and 2.07" in str(data["meta"]["warnings"]) and not data["meta"]["complete"], data)
    code, data = offline(PAGES, "asset", "PAK-REA-R582")
    check("a figure above 100 percent is flagged", data["results"][0]["planned_unavailability_percent"] == 1360.9 and "DOUBTFUL" in str(data["meta"]["warnings"]), data)

    code, data = offline(PAGES, "list", "--kind", "circuit")
    check("class averages are not equipment", code == 0 and data["results"] and all(r["class"].startswith("CCT") and "Index" not in r["equipment"] for r in data["results"]), data)
    code, data = offline(PAGES, "list", "--interrupted")
    check("only interrupted equipment", {r["equipment"] for r in data["results"]} == {"HEN-MPE-1", "HEN-MPE-2"}, data)
    code, data = offline(PAGES, "list", "--interrupted", "--kind", "hvdc")
    check("no interruptions is a true empty answer", code == 0 and data["results"] == [] and data["meta"]["complete"], data)
    code, data = offline(PAGES, "list", "--limit", "2")
    check("a cut list says so", data["meta"]["returned"] == 2 < data["meta"]["total"] and not data["meta"]["complete"], data["meta"])
    code, data = offline(edited(("HWA-SFD-1,2025", "HWA-SFD-9,2025")), "asset", "HWA-SFD-1")
    check("equipment missing from the year is explained", code == 0 and data["results"] == [] and "Not reported for 2025: HWA-SFD-1 (reported 2019 to 2024)" in str(data["meta"]["warnings"]), data)

    code, data = offline(PAGES, "national")
    figures = {r["measure"]: r["value"] for r in data["results"]}
    check("national measures", code == 0 and len(figures) == 5 and figures["Total impact of interruptions (measured in system minutes)"] == 5.77 and
          figures["Number of loss of supply events greater than 1 system minute"] == 2, data)
    code, data = offline(PAGES, "causes", "--events", "annual", "--year", "2024")
    causes = {r["cause"]: r for r in data["results"]}
    check("each year comes from its newest disclosure", causes["Total Unplanned"]["value"] == 2.52 and causes["Total Unplanned"]["disclosure_year"] == 2025, data)
    check("a heading row without a figure is left out", "Transpower Unplanned" not in causes, causes)

    for bad, words in ((("asset", "Henderson"), "HEN-MPE-1"), (("asset", "ZZZ-9"), "Examples"), (("asset", ""), "empty"), (("asset", "HEN-MPE-1", "--year", "2030"), "run from"),
                       (("list", "--kind", "pylon"), "invalid choice"), (("national", "--year", "25"), "expected a year"), (("national", "--year", "2025", "--all-years"), "not both")):
        code, data = offline(PAGES, *bad)
        check(f"refuses {' '.join(bad)}", code == 2 and words in data["error"]["message"], data)

    code, data = offline(edited(("HEN-MPE-1,2025,NA,MWh,2.43", "HEN-MPE-1,2025,NA,MWh,tbc")), "asset", "HEN-MPE")
    check("one unreadable figure is named and the rest returned", code == 0 and len(data["results"]) == 2 and data["results"][0]["unplanned_unserved_mwh"] is None and
          data["results"][0]["unplanned_interruptions"] == 1 and data["meta"]["skipped_records"] == 1 and not data["meta"]["complete"], data)
    code, data = offline(edited(("Number Unplanned Interruptions", "Unplanned count")), "list", "--interrupted")
    check("a renamed measure is an error, not an empty answer", code == 6 and "unplanned_interruptions" in data["error"]["message"], data)
    code, data = offline(edited(("DISC_YR", "YEAR")), "national")
    check("a renamed column is an error", code == 6 and "DISC_YR" in data["error"]["message"], data)
    code, data = offline(edited(("G4(iii):", "G4(iv):")), "causes")
    check("a missing schedule is an error", code == 6, data)
    code, data = offline({**PAGES, FILE: PAGES[FILE][:900]}, "national")
    check("a cut-off file is an error", code == 6 and "gzipped" in data["error"]["message"], data)
    code, data = offline({**PAGES, FILE: gzip.compress(b"")}, "national")
    check("an empty file is an error", code == 6, data)
    code, data = offline({**PAGES, "/information-disclosed-by-transpower/": b"<p>Transpower_ID_</p>"}, "national")
    check("a page without the file is an error", code == 6, data)
    code, data = offline({**PAGES, FILE: support.SkillError(4, "network error: blocked")}, "national")
    check("a block is reported", code == 4 and data["error"]["type"] == "blocked", data)
    with mock.patch.object(support, "today", lambda: date(2028, 12, 1)):
        code, data = offline(PAGES, "national")
    check("old figures are flagged", "STALE" in str(data["meta"]["warnings"]), data["meta"])
    check("plain text", "HEN-MPE-1 | CCT - 110 | 2025 | 1" in text(PAGES, "asset", "HEN-MPE-1"))


if __name__ == "__main__":
    run()
