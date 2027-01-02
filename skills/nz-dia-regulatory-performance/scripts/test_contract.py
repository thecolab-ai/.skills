#!/usr/bin/env python3
"""Offline checks of nz-dia-regulatory-performance against trimmed copies of DIA's report pages."""
import json

import cli
from contract_test import audit_skill
from harness import SKILL, ask, bad, check_outages, fixture, good

CONTENTS = "https://www.dia.govt.nz/Annual-Report-2025-2026"
RESULTS = CONTENTS + "---3"
OLDER = "https://www.dia.govt.nz/Annual-Report-2023-24"


def check_fixtures() -> None:
    pages = {cli.INDEX: fixture("reports.html"), CONTENTS: fixture("contents-2026.html"), RESULTS: fixture("results-2026.html")}
    report = pages[RESULTS]
    undated = {**pages, RESULTS: report.replace("year ended", "period ended")}
    assert "year ended not stated" in ask(["measures"], undated, text=True)[1]
    for changed in (report.replace("2025/26", "2022/23"), report.replace("2025/26", "2022/23", 1),
                    report.replace("year ended 30 June 2026", "year ended 30 June 2024"), report.replace("$000", "$m")):
        bad(["measures"], {**pages, RESULTS: changed}, 6)
    every = good(["measures"], pages)
    meta = every["meta"]
    assert meta["latest_data"] == "2026-06-30" and meta["report_year"] == "2025/26" and not meta["partial"], meta["skipped"]
    assert meta["source_url"] == RESULTS and meta["returned"] == len(every["results"]) == 20

    # A result keeps its standard, the year before, the published mark and the notes it points to.
    venues = good(["measures", "gambling", "venues"], pages)["results"]
    assert len(venues) == 1
    row = venues[0]
    assert (row["id"], row["actual"], row["standard"], row["previous_actual"]) == ("2.75", "78%", "At least 85%", "85%")
    assert row["standard_met"] is None and row["mark"] is None  # the page leaves this cell empty
    assert [note["number"] for note in row["notes"]] == [1, 2] and "delays in closing inspections" in row["notes"][1]["text"]
    assert "Percentage of venues assessed as compliant by year" in row["notes"][0]["text"]  # a list inside the note
    charities = good(["measures", "--category", "charities"], pages)["results"]
    assert [(item["id"], item["actual"], item["standard_met"]) for item in charities] == [
        ("2.70", "90%", True), ("2.71", "100%", True), ("2.72", "70%", False)]
    assert "averaged 3.5 out of 5" in charities[2]["notes"][0]["text"]
    assert [item["id"] for item in good(["measures", "charity"], pages)["results"]][:1] == ["2.70"]
    assert good(["measures", "--id", "2.80"], pages)["results"][0]["topic"].startswith("Anti-Money Laundering")
    missing = good(["measures", "wharves", "annual business plan"], pages)["results"][0]
    assert missing["actual"] == "Result not available" and missing["standard_met"] is None
    amber = good(["measures", "digital identity services"], pages)["results"][0]
    assert amber["mark"] == "A tick in a yellow circle" and amber["standard_met"] is None
    assert {item["id"] for item in good(["measures", "--result", "not-met"], pages)["results"]} == {"1.10", "2.72"}

    spending = good(["spending", "--category", "Charities Regulation"], pages)["results"][0]
    expenses = next(line for line in spending["lines"] if line["line"] == "Expenses")
    assert spending["unit"] == "$000" and spending["columns"][-1].startswith("Actual 2026") and expenses["values"][-1] == "6,900"
    unnamed = good(["spending", "--category", "Capital Expenditure Permanent"], pages)["results"][0]["lines"][0]
    assert unnamed["line"] is None and unnamed["values"][-1] == "60,530"
    groups = good(["categories"], pages)["results"]
    assert any(item["summary"] == "Achieved 12 out of 15 performance standards 80%" for item in groups)

    # Nothing found is an answer. A damaged row or a lost note is named, and the rest stays.
    assert good(["measures", "lighthouse"], pages)["results"] == []
    page = pages[RESULTS]
    for old, new in (("<p>2.71</p>", "<p>two</p>"), ("Note 3 &ndash;", "Remark &ndash;")):
        assert old in page
        partial = good(["measures"], {**pages, RESULTS: page.replace(old, new)})["meta"]
        assert partial["partial"] and partial["skipped_count"] >= 1
    code, text = ask(["measures", "gambling"], pages, text=True)
    assert code == 0 and "no mark published" in text and "Note 2: This measure" in text and RESULTS in text
    assert ask(["spending"], pages, text=True)[0] == ask(["categories"], pages, text=True)[0] == 0

    # Years that exist only as a PDF, or not at all.
    pdf_only = {**pages, OLDER: "<html><body><a href='Annual-Report-2023-24---8'>Financial and non-financial results</a></body></html>",
                OLDER + "---8": "<html><body><h1>Results</h1><p>PDF, 6.9MB</p></body></html>"}
    bad(["measures", "--year", "2023/24"], pdf_only, 7, "only as a PDF", OLDER + "---8")
    bad(["measures", "--year", "1990/91"], pages, 2, "2025/26")
    bad(["measures"], {**pages, RESULTS: page.replace("2024/25", "last year")}, 6, "other columns")
    for args in (["measures", "--year", "2026"], ["measures", "--id", "9.99"], ["measures", "--id", "venues"], ["measures", " "],
                 ["measures", "--category", "Fishing"], ["measures", "--result", "good"], ["spending", "--category", "policy"]):
        bad(args, pages, 2)
    check_outages(["measures"], cli.INDEX)


if __name__ == "__main__":
    check_fixtures()
    audit = audit_skill(SKILL)
    print(json.dumps(audit, indent=2, ensure_ascii=False))
    raise SystemExit(0 if audit["ok"] else 1)
