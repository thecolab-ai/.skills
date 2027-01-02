#!/usr/bin/env python3
"""Offline checks on trimmed copies of the real page and workbook."""
import io
import zipfile
from datetime import date
from unittest import mock

import support
from harness import FIXTURES, check, offline, text

LIVE_PROBES = (
    (("satisfaction", "--question", "security inspection"), 6),
    (("charges", "--airport", "Wellington"), 10),
)
FILE = "Regulated-airports-information-disclosure-database-to-December-2025.xlsx"
PAGES = {"/information-disclosed-by-airports/": (FIXTURES / "index.html").read_bytes(), FILE: (FIXTURES / "database.xlsx").read_bytes()}


def edited(*changes: tuple[str, str]) -> dict:
    """The workbook with replacements in its text. Each must hit something."""
    out, hits = io.BytesIO(), {old: 0 for old, _ in changes}
    with zipfile.ZipFile(io.BytesIO(PAGES[FILE])) as source, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for name in source.namelist():
            body = source.read(name).decode()
            for old, new in changes:
                hits[old] += body.count(old)
                body = body.replace(old, new)
            target.writestr(name, body)
    assert all(hits.values()), hits
    return {**PAGES, FILE: out.getvalue()}


def run() -> None:
    code, data = offline(edited(("<v>4.1449999999999996</v>", "<v>0.4</v>")), "satisfaction", "--airport", "Auckland", "--question", "security", "--terminal", "domestic")
    check("positive score below 1 is invalid", code == 0 and data["results"][0]["annual_average"] is None and not data["meta"]["complete"])
    code, data = offline(edited(("score out of 5", "minutes")), "satisfaction")
    check("scores require the stated scale", code == 6)
    code, data = offline(edited(("<v>2025</v>", "<v>2099</v>")), "satisfaction")
    check("year must agree with the reporting period", code == 6 or not data["meta"]["complete"])
    from pathlib import Path
    guide = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
    check("licence link and exception", "https://www.comcom.govt.nz/using-our-website/copyright/" in guide and "third-party" in guide)
    with mock.patch.object(support, "today", lambda: date(2026, 12, 30)):
        checks()


def checks() -> None:
    code, data = offline(PAGES, "satisfaction", "--question", "security inspection", "--terminal", "domestic")
    scores = {r["airport"]: r["annual_average"] for r in data["results"]}
    check("published scores", code == 0 and scores == {"Auckland": 4.145, "Christchurch": 4.2504, "Wellington": 4.3225}, data)
    check("each airport has its own year", {r["airport"]: r["period_end"] for r in data["results"]} == {"Auckland": "2025-06-30", "Christchurch": "2025-06-30", "Wellington": "2025-03-31"}, data)
    check("provenance", data["meta"]["latest_data"] == "2025-06-30" and data["meta"]["file_release"] == "Version 1.6 7 May 2026" and data["meta"]["complete"], data["meta"])
    code, data = offline(PAGES, "satisfaction", "--airport", "Wellington Airport", "--question", "security")
    check("the word airport is optional, and dates follow the airport", data["meta"]["latest_data"] == "2025-03-31" and len(data["results"]) == 2, data)
    code, data = offline(PAGES, "satisfaction", "--airport", "Auckland")
    check("questions without scores are counted, not shown as 0", code == 0 and data["meta"]["questions_without_scores"] >= 1 and all(r["annual_average"] for r in data["results"]), data)
    code, data = offline(PAGES, "satisfaction", "--airport", "Wellington", "--year", "2021")
    check("a year without a survey is explained", code == 0 and data["results"] == [] and "no scores" in str(data["meta"]["warnings"]), data)
    code, data = offline(PAGES, "satisfaction", "--airport", "Christchurch", "--year", "2018", "--terminal", "international")
    row = data["results"][0]
    check("a missing quarter is blank and the wrong average is flagged", row["quarter_4"] is None and row["annual_average"] == 3.246 and "DOUBTFUL" in str(data["meta"]["warnings"]), data)

    code, data = offline(PAGES, "interruptions", "--service", "airbridges")
    check("interruptions", {r["airport"]: (r["interruptions"], r["hours"]) for r in data["results"]} == {"Auckland": (69, 178.2667), "Christchurch": (4, 2.2), "Wellington": (5, 22.65)}, data)
    code, data = offline(PAGES, "interruptions", "--service", "airbridges", "--airport", "auckland", "--causes")
    check("causes add up to the total", {r["cause"]: r["interruptions"] for r in data["results"]} == {"airports": 33, "airlines/other": 16, "undetermined reasons": 20, "total": 69}, data)
    code, data = offline(PAGES, "interruptions", "--service", "runway", "--airport", "Wellington")
    check("no interruptions is 0 and unreported hours stay blank", data["results"][0]["interruptions"] == 0 and data["results"][0]["hours"] is None, data)
    code, data = offline(PAGES, "interruptions", "--service", "ground power", "--airport", "Auckland")
    check("ground power as a percentage", data["results"][0]["percent_of_time_unavailable"] == 0.07, data)
    code, data = offline(PAGES, "interruptions", "--airport", "Auckland", "--service", "runway", "--all-years")
    check("every year, newest first", [r["disclosure_year"] for r in data["results"]] == [2025, 2024], data)

    code, data = offline(PAGES, "charges", "--per", "passenger")
    both = {r["airport"]: r["value"] for r in data["results"] if r["basis"].endswith("international passenger") and "airfield" in r["charge"]}
    check("charges", code == 0 and {a: round(v, 2) for a, v in both.items()} == {"Auckland": 35.55, "Christchurch": 14.34, "Wellington": 32.11}, data)
    code, data = offline(PAGES, "charges", "--limit", "3")
    check("a cut list says so", data["meta"]["returned"] == 3 < data["meta"]["total"] and not data["meta"]["complete"], data["meta"])

    for bad, words in ((("charges", "--airport", "Queenstown"), "Auckland; Christchurch; Wellington"), (("satisfaction", "--question", "wifi"), "Security inspection"),
                       (("interruptions", "--service", "parking"), "Runway"), (("charges", "--year", "2030"), "run from"), (("charges", "--year", "2025", "--all-years"), "not both"),
                       (("satisfaction", "--terminal", "regional"), "invalid choice"), (("charges", "--airport", ""), "empty")):
        code, data = offline(PAGES, *bad)
        check(f"refuses {' '.join(bad)}", code == 2 and words in data["error"]["message"], data)

    code, data = offline(edited(("<v>4.1449999999999996</v>", "<v>9.9</v>")), "satisfaction", "--airport", "Auckland", "--question", "security", "--terminal", "domestic")
    check("one impossible score is named and the rest returned", code == 0 and data["results"][0]["annual_average"] is None and data["results"][0]["quarter_1"] == 4.12 and
          data["meta"]["skipped_records"] == 1 and not data["meta"]["complete"], data)
    code, data = offline(edited(("Period ending", "Finish")), "charges")
    check("a renamed column is an error", code == 6 and "Period ending" in data["error"]["message"], data)
    code, data = offline(edited(("17b: Pricing", "17c: Pricing")), "charges")
    check("a missing schedule is an error", code == 6 and "17b" in data["error"]["message"], data)
    code, data = offline(edited(("Number of interruptions", "Count of breaks"), ("Hours interrupted", "Hours lost")), "interruptions")
    check("renamed measures are an error, not an empty answer", code == 6, data)
    code, data = offline({**PAGES, FILE: PAGES[FILE][:5000]}, "charges")
    check("a cut-off workbook is an error", code == 6, data)
    code, data = offline({**PAGES, "/information-disclosed-by-airports/": b"<p>airports</p>"}, "charges")
    check("a page without the workbook is an error", code == 6 and "found 0" in data["error"]["message"], data)
    code, data = offline({**PAGES, FILE: support.SkillError(4, "network error: blocked")}, "charges")
    check("a block is reported", code == 4 and data["error"]["type"] == "blocked", data)
    with mock.patch.object(support, "today", lambda: date(2028, 12, 1)):
        code, data = offline(PAGES, "charges")
    check("old figures are flagged", "STALE" in str(data["meta"]["warnings"]), data["meta"])
    check("plain text", "Auckland | 2025" in text(PAGES, "charges"))


if __name__ == "__main__":
    run()
