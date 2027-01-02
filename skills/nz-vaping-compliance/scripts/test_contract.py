#!/usr/bin/env python3
"""Deterministic checks of the compliance page, its three downloads and every failure."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402
from offline import ask, check_failures, saved  # noqa: E402

FILES = cli.BASE + "/system/files/2026-10/"
VISITS, BUYS, FINES = (FILES + n for n in ("vaping-compliancevisits-yearcomparison-october2026_1.csv",
                                           "vaping-cpos-yearcomparison-october2026_2.csv",
                                           "vaping-infringements-yearlycomparison-october2026_1.csv"))
PAGE = saved("page.html")
SITE = {cli.URL: PAGE, VISITS: saved("visits.csv"), BUYS: saved("purchases.csv"), FINES: saved("infringements.csv")}


def check_fixtures():
    data = ask(SITE, "latest")
    assert [(x["measure"], x["quarter"], x["year"], x["value"]) for x in data["results"]] == [
        ("visits", "Jul-Sep", 2026, 1457), ("controlled-purchases", "Jul-Sep", 2026, 1723), ("infringements", "Jul-Sep", 2026, 121)]
    assert data["meta"]["latest_data"] == "2026-09-30" and data["meta"]["page_updated"] == "2026-10-19"
    assert data["results"][1]["source_url"] == BUYS and "stale" not in data["meta"]
    # A blank quarter is unknown, never zero, and is still a complete answer.
    blank = ask(SITE, "quarters", "--measure", "fines", "--quarter", "Q4", "--year", "2026")
    assert [x["value"] for x in blank["results"]] == [None] and not blank["meta"]["partial"] and blank["asked"] == [cli.URL, FINES]
    assert "no figure published" in ask(SITE, "quarters", "--quarter", "oct–dec", "--year", "2026", text=True)
    assert len(ask(SITE, "quarters")["results"]) == 36
    assert [x["value"] for x in ask(SITE, "quarters", "--measure", "CPO", "--quarter", "july to september")["results"]] == [738, 1616, 1723]
    totals = ask(SITE, "totals")
    assert len(totals["results"]) == 9 and totals["asked"] == [cli.URL]
    for row in totals["results"]:  # what the page prints agrees with its own downloads
        parts = ask(SITE, "quarters", "--measure", row["measure"], "--year", str(row["year"]))["results"]
        assert sum(x["value"] or 0 for x in parts) == row["value"]
    for words in (("quarters", "--year", "2020"), ("totals", "--year", "2020"), ("quarters", "--quarter", "q5"),
                  ("latest", "--measure", "prosecutions"), ("latest", "--measure", ""), ("latest", "--page", "2"), ()):
        ask(SITE, *words, code=2)

    # One bad cell, row or download costs only itself, is named, and matters only to questions it touches.
    odd = {**SITE, VISITS: SITE[VISITS].replace(b"1457", b"n/a")}
    data = ask(odd, "quarters", "--year", "2026")
    assert len(data["results"]) == 11 and "visits Jul-Sep 2026" in data["meta"]["skipped_records"][0] and "PARTIAL" in data["meta"]["note"]
    assert not ask(odd, "quarters", "--year", "2025")["meta"]["partial"]
    ask(odd, "quarters", "--year", "2026", "--quarter", "q3", "--measure", "visits", code=6)
    data = ask({**SITE, BUYS: SITE[BUYS].replace(b"Oct - Dec,700,1484,\r\n", b"")}, "quarters")
    assert len(data["results"]) == 33 and "Oct-Dec is missing" in data["meta"]["note"]
    gone = {**SITE, BUYS: cli.r.nzfetch.UnexpectedReply("HTTP 404")}
    assert [x["measure"] for x in ask(gone, "latest")["results"]] == ["visits", "infringements"]
    ask(gone, "latest", "--measure", "cpos", code=6)
    ask({**SITE, BUYS: b"<html>blocked</html>"}, "latest", "--measure", "cpos", code=6)
    ask({**SITE, BUYS: b",2024,Total\r\nJan - Mar,1,2\r\n"}, "latest", "--measure", "cpos", code=6)
    renamed = {**SITE, cli.URL: PAGE.replace(b"Graph 3: Infringements issued", b"Graph 3: Warnings issued")}
    assert ask(renamed, "latest")["meta"]["skipped_records"] == ["infringements: chart not on the page"]
    ask(renamed, "latest", "--measure", "infringements", code=6)
    # One chart without its CSV, or shown twice, costs only that measure. Its printed totals still answer.
    lost = {**SITE, cli.URL: PAGE.replace(b"vaping-cpos-yearcomparison-october2026_2.csv", b"cpos.xlsx")}
    data = ask(lost, "latest")
    assert [x["measure"] for x in data["results"]] == ["visits", "infringements"] and "no CSV" in data["meta"]["skipped_records"][0]
    ask(lost, "latest", "--measure", "cpos", code=6)
    assert ask(lost, "totals")["meta"]["total"] == 9
    twice = {**SITE, cli.URL: PAGE.replace(b"Graph 3: Infringements issued", b"Graph 3: CPOs carried out")}
    for command in ("latest", "totals"):
        data = ask(twice, command)
        assert {x["measure"] for x in data["results"]} == {"visits"} and any("twice" in x for x in data["meta"]["skipped_records"])
    whole = {**SITE, cli.URL: PAGE.replace(b'"/system/files/', b'"https://www.health.govt.nz/system/files/')}
    assert ask(whole, "latest")["meta"]["total"] == 3
    # The update date is a detail, and a file with no figures yet is named rather than dropped.
    data = ask({**SITE, cli.URL: PAGE.replace(b"19 October 2026", b"19 Oct 2026")}, "latest")
    assert data["meta"]["total"] == 3 and "page_updated" not in data["meta"]
    data = ask({**SITE, VISITS: b",2027\r\nJan - Mar,\r\nApr - June,\r\nJul - Sep,\r\nOct - Dec,\r\n"}, "latest")
    assert data["meta"]["skipped_records"] == ["visits: no figure in any quarter"] and data["meta"]["total"] == 2
    # New file names are followed, and an old series says so.
    moved = {cli.URL: PAGE.replace(b"2026-10/", b"2027-01/"), **{k.replace("2026-10/", "2027-01/"): v for k, v in SITE.items() if k != cli.URL}}
    assert ask(moved, "latest")["meta"]["total"] == 3
    late = ask(SITE, "latest", now=cli.r.datetime(2027, 8, 1, tzinfo=cli.r.nztime.NZ))
    assert "days ago" in late["meta"]["stale"] and "STALE" in late["meta"]["note"]
    check_failures(SITE, cli.URL, "latest")
    ask({**SITE, **{u: cli.r.nzfetch.Blocked("challenge") for u in (VISITS, BUYS, FINES)}}, "latest", code=4)


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_fixtures()
        report["checks"].append("quarters, blanks, totals, partial answers and failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
