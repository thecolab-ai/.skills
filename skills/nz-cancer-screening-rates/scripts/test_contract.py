#!/usr/bin/env python3
"""Deterministic checks of report discovery, figure matching, percentages and failures."""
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
BOWEL, BREAST, CERVICAL = (FILES + n for n in ("fig8-bowel-screening-participation_1.csv", "fig9-breast-screening-coverage_0.csv",
                                               "fig10-cervical-screening-coverage_0.csv"))
SITE = {cli.report.INDEX: saved("index.html"), REPORT: saved("report.html"), BOWEL: saved("bowel.csv"), BREAST: saved("breast.csv"),
        CERVICAL: saved("cervical.csv")}


def check_fixtures():
    data = ask(SITE, "latest", "--group", "total")
    assert [(x["programme"], x["percent"], x["as_at"]) for x in data["results"]] == [
        ("breast", 68.3, "2025-12"), ("bowel", 58.4, "2025-09"), ("cervical", 75.3, "2025-12")]
    meta = data["meta"]
    assert meta["report"].endswith("2025") and meta["published"] == "2026-09-07" and meta["latest_data"] == "2025-12"
    assert "Participation is defined as" in meta["programmes"][1]["report_says"] and "at least 70%" in meta["programmes"][0]["report_says"]
    assert len(ask(SITE, "latest")["results"]) == 15 and len(ask(SITE, "history")["results"]) == 5 * (11 + 6 + 11)
    maori = ask(SITE, "history", "--programme", "smear", "--group", "Maori")
    assert [x["percent"] for x in maori["results"]][-2:] == [65.7, 69.1] and maori["results"][0]["as_at"] is None
    assert maori["asked"] == [cli.report.INDEX, REPORT, CERVICAL]
    early = ask(SITE, "history", "--year", "2016", "--group", "total")
    assert len(early["results"]) == 2 and "bowel (2020 to 2025)" in early["meta"]["note"]
    for words in (("latest", "--programme", "lung"), ("latest", "--group", "Indian"), ("history", "--year", "2010"), ("latest", "--year", "2025"),
                  ("latest", "--group="), ()):
        ask(SITE, *words, code=2)
    assert "breast 2025-12 Total: 68.3%" in ask(SITE, "latest", text=True)

    # One odd cell or one lost file leaves the rest standing and is named.
    odd = {**SITE, BREAST: SITE[BREAST].replace(b"0.683", b"tbc")}
    data = ask(odd, "latest")
    assert len(data["results"]) == 14 and "breast 2025 Total 'tbc'" in data["meta"]["skipped_records"]
    assert not ask(odd, "latest", "--group", "asian")["meta"]["partial"]
    ask(odd, "latest", "--programme", "breast", "--group", "total", code=6)
    data = ask({**SITE, BREAST: SITE[BREAST].replace(b"2025,0.633,0.67,0.576,0.722,0.683", b"2025,,,,,")}, "latest", "--programme", "breast")
    assert {x["year"] for x in data["results"]} == {2024} and data["meta"]["partial"]  # falls back a year, but never quietly
    ask({**SITE, BREAST: SITE[BREAST].replace(b"0.", b"")}, "latest", "--programme", "breast", code=6)  # no longer fractions
    lost = ask({**SITE, BOWEL: cli.r.nzfetch.UnexpectedReply("HTTP 404")}, "latest")
    assert lost["meta"]["partial"] and {x["programme"] for x in lost["results"]} == {"breast", "cervical"}
    renamed = {**SITE, REPORT: SITE[REPORT].replace(b"Figure 9: Breast screening coverage", b"Figure 9: Breast cancer")}
    assert "breast: no single coverage figure" in ask(renamed, "latest")["meta"]["skipped_records"][0]
    ask(renamed, "latest", "--programme", "breast", code=6)
    # A group renamed in one file, or an odd publication date, does not lose the other programmes or the newest report.
    data = ask({**SITE, BOWEL: SITE[BOWEL].replace(b"Asian peoples", b"Asian")}, "latest", "--group", "asian")
    assert {x["programme"] for x in data["results"]} == {"breast", "cervical"} and data["meta"]["partial"]
    dates = SITE[cli.report.INDEX]
    assert dates.count(b"7 September 2026") == 1
    for odd_date in (b"7 Sept 2026", b""):
        meta = ask({**SITE, cli.report.INDEX: dates.replace(b"7 September 2026", odd_date)}, "latest")["meta"]
        assert meta["report"].endswith("2025") and "published" not in meta
    # The ages each programme covers are part of what the report says about it.
    assert [p["report_says"].count("aged") > 0 for p in ask(SITE, "latest")["meta"]["programmes"]] == [True] * 3
    # Figure numbers change between reports. A report with no online version yet falls back and says so.
    assert ask({**SITE, REPORT: SITE[REPORT].replace(b"Figure 9:", b"Figure 13:")}, "latest")["meta"]["total"] == 15
    gone = cli.r.nzfetch.UnexpectedReply("HTTP 404")
    gone.status = 404
    older = ask({**SITE, REPORT: gone, BEFORE: SITE[REPORT]}, "latest")
    assert older["meta"]["report"].endswith("2024") and "no online version yet" in older["meta"]["note"]
    assert "STALE" in ask(SITE, "latest", now=cli.r.datetime(2029, 1, 1, tzinfo=cli.r.nztime.NZ))["meta"]["note"]
    check_failures(SITE, cli.report.INDEX, "latest")
    check_failures(SITE, REPORT, "latest")
    ask({**SITE, **{u: cli.r.nzfetch.Blocked("challenge") for u in (BOWEL, BREAST, CERVICAL)}}, "latest", code=4)


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_fixtures()
        report["checks"].append("report discovery, percentages, partial answers and failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
