#!/usr/bin/env python3
"""Deterministic checks of figure matching, district and yearly rates and failures."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402
from offline import ask, check_failures, saved  # noqa: E402

BASE = cli.report.BASE
REPORT = BASE + "/publications/health-and-independence-report-2025-online-version"
BEFORE = REPORT.replace("2025", "2024")
FILES = BASE + "/system/files/2026-08/"
AGE, ETHNIC, DISTRICT = (FILES + n for n in ("fig15-estimated-rates-diabetes.csv", "fig16-estimated-rates-diabetes_0.csv", "fig17-diabetes-districts.csv"))
SITE = {cli.report.INDEX: saved("index.html"), REPORT: saved("report.html"), AGE: saved("age.csv"), ETHNIC: saved("ethnicity.csv"),
        DISTRICT: saved("district.csv")}


def check_fixtures():
    data = ask(SITE, "district")
    rows = {x["district"]: x["rate_per_1000"] for x in data["results"]}
    assert len(rows) == 21 and rows["Counties Manukau"] == 80.0 and rows["National"] == 46.7 and rows["Waitematā"] == 47.1
    meta = data["meta"]
    assert meta["latest_data"] == "2024-12-31" and meta["published"] == "2026-09-07" and meta["data_url"] == DISTRICT and "346,800" in meta["report_says"]
    assert ask(SITE, "district", "--district", "Tairawhiti")["results"] == [
        {"year": 2024, "district": "Tairāwhiti", "rate_per_1000": 52.5, "age_standardised": True}]
    assert ask(SITE, "district", "--district", "capital and coast")["results"][0]["rate_per_1000"] == 39.6
    ages = ask(SITE, "age")
    assert len(ages["results"]) == 77 and ages["asked"][-1] == AGE and not ages["results"][0]["age_standardised"]
    young = ask(SITE, "age", "--group", "25\u201334")["results"]
    assert (young[0]["year"], young[0]["rate_per_1000"], young[-1]["year"], young[-1]["rate_per_1000"]) == (2014, 14.8, 2024, 24.8)
    assert ask(SITE, "age", "--group", "75 and over", "--year", "2024")["results"][0]["rate_per_1000"] == 186.3
    assert [x["rate_per_1000"] for x in ask(SITE, "ethnicity", "--year", "2024")["results"]] == [82.1, 136.2, 102.7, 33.1]
    assert "2024 National: 46.7 per 1,000 people (age-standardised)" in ask(SITE, "district", text=True)
    for words in (("district", "--district", "Otago"), ("age", "--group", "0-14"), ("ethnicity", "--group", "Asian"), ("age", "--year", "2009"),
                  ("ethnicity", "--year", "2025"), ("district", "--year", "2023"), ()):
        ask(SITE, *words, code=2)

    # One odd cell, row or column costs only itself, and a missing district is named.
    odd = {**SITE, DISTRICT: SITE[DISTRICT].replace(b" 50.0 ", b" n/a ")}
    data = ask(odd, "district")
    assert len(data["results"]) == 20 and "Waikato" in data["meta"]["skipped_records"][0]
    assert not ask(odd, "district", "--district", "Lakes")["meta"]["partial"]
    ask(odd, "district", "--district", "Waikato", code=6)
    lost = ask({**SITE, DISTRICT: SITE[DISTRICT].replace(b"Lakes, 47.8 ", b",")}, "district")
    assert len(lost["results"]) == 20 and lost["meta"]["skipped_records"] == ["Lakes: no row in the download"]
    merged = ask({**SITE, DISTRICT: SITE[DISTRICT].replace(b"Lakes", b"Te Manawa Taki")}, "district")
    assert len(merged["results"]) == 20 and "unknown or repeated" in merged["meta"]["skipped_records"][0]
    data = ask({**SITE, AGE: SITE[AGE].replace(b"24.8", b"S")}, "age", "--group", "25-34")
    assert len(data["results"]) == 10 and data["meta"]["partial"]
    data = ask({**SITE, ETHNIC: SITE[ETHNIC].replace(b"Indian", b"Asian")}, "ethnicity", "--year", "2024")
    assert len(data["results"]) == 3 and "unknown ethnicity column 'Asian'" in data["meta"]["skipped_records"]
    ask({**SITE, DISTRICT: SITE[DISTRICT].replace(b"Rate", b"Number")}, "district", code=6)
    ask({**SITE, AGE: b"<html>moved</html>"}, "age", code=6)
    # An odd or missing publication date does not lose the report, or let an older one pass as the newest.
    dates = SITE[cli.report.INDEX]
    assert dates.count(b"7 September 2026") == 1
    for written in (b"7 Sept 2026", b""):
        meta = ask({**SITE, cli.report.INDEX: dates.replace(b"7 September 2026", written)}, "district")["meta"]
        assert meta["report"].endswith("2025") and "published" not in meta
    # A later report without the district map must not be answered from something else.
    ask({**SITE, REPORT: SITE[REPORT].replace(b"by district, 2024", b"by region, 2024")}, "district", code=6)
    gone = cli.r.nzfetch.UnexpectedReply("HTTP 404")
    gone.status = 404
    assert "no online version yet" in ask({**SITE, REPORT: gone, BEFORE: SITE[REPORT]}, "district")["meta"]["note"]
    assert "STALE" in ask(SITE, "age", now=cli.r.datetime(2028, 6, 1, tzinfo=cli.r.nztime.NZ))["meta"]["note"]
    check_failures(SITE, cli.report.INDEX, "district")
    check_failures(SITE, REPORT, "age")
    ask({**SITE, DISTRICT: cli.r.nzfetch.Blocked("challenge")}, "district", code=4)


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_fixtures()
        report["checks"].append("districts, yearly rates, partial answers and failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
