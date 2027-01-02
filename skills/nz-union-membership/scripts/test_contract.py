#!/usr/bin/env python3
"""Check the union reports without network access."""
import json

import kit
from cli import INDEX, main
from offline import ROOT, check_failures, invoke, saved
from contract_test import audit_skill

URL = {y: f"{INDEX}{y}/" for y in (2021, 2022, 2023, 2024, 2025)}
PAGES = {INDEX: saved("index.html"), **{URL[y]: saved(f"{y}.html") for y in (2021, 2022, 2025)}}


def ask(*args, expected=0, replies=PAGES, **kw):
    return invoke(main, args, replies, expected, **kw)


def edited(year, *changes):
    page = PAGES[URL[year]]
    for old, new in changes:
        assert old.encode() in page, old
        page = page.replace(old.encode(), new.encode())
    return {**PAGES, URL[year]: page}


def check_fixture():
    one = ask("union", "e tu")
    assert one["meta"]["latest_data"] == "2025-03-01" and one["meta"]["page_updated"] == "2026-05-25"
    assert [(r["union"], r["members"], r["filed"]) for r in one["results"]] == [("E TŪ INCORPORATED", 47794, True)]
    # No return is not zero, a real zero stays zero, and an unexplained dash is unknown.
    assert [(r["members"], r["filed"]) for r in ask("union", "aotearoa tech")["results"]] == [(None, False)]
    assert [(r["members"], r["filed"]) for r in ask("union", "school business")["results"]] == [(0, True)]
    assert [(r["members"], r["filed"]) for r in ask("union", "school business", "--year", "2022")["results"]] == [(None, None)]
    assert ask("union", "northern")["results"][0]["footnote"].startswith("Amalgamated with")
    old = ask("union", "first union", "--year", "2021")["results"][0]
    assert old["members"] == 30554 and old["published_value"] == "30,554 [7]" and "365 members" in old["footnote"]
    assert "initials" in " ".join(ask("union", "PSA")["meta"]["warnings"])
    # A name that is not there is an empty answer. A year that is not there is an error.
    none = ask("union", "zzz")
    assert none["results"] == [] and "zzz" in none["meta"]["note"] and not none["meta"]["partial"]
    assert "No union name matches" in ask("union", "zzz", text=True)
    for bad in (("union", "nurses", "--year", "1999"), ("union", ""), ("union", "!!"), ("industry", "zzz"), ("list", "--limit", "0"),
                ("union", "x", "--history", "--year", "2021"), ("nothing",)):
        ask(*bad, expected=2)
    # History keeps the years that were read and names the ones that were not.
    lost = {URL[2024]: kit.nzfetch.FetchError("timed out"), URL[2023]: b"<html></html>"}
    past = ask("union", "first union", "--history", replies={**PAGES, **lost})
    assert past["meta"]["partial"] and past["meta"]["years"] == [2025, 2022, 2021] and len(past["results"]) == 3
    assert sum(w.startswith("Year not read") for w in past["meta"]["warnings"]) == 2
    partial = ask("union", "zzz", "--history", replies={**PAGES, **lost})
    assert "2024" not in partial["meta"]["note"] and "2023" not in partial["meta"]["note"]
    damaged = ask("list", replies=edited(2025, ("83,894", "8,3894")))
    assert damaged["meta"]["partial"] and damaged["results"][0]["members"] == 62754
    dashes = ask("list", "--not-filed", replies=edited(2025, ("N/R", "-")))
    assert not dashes["results"] and "Every union" not in dashes["meta"]["note"]
    stopped = ask("union", "PSA", "--history", replies={**PAGES, **lost, URL[2023]: kit.nzfetch.Blocked("403")})
    assert stopped["asked"][-1] == URL[2023]
    top = ask("list", "--limit", "2")
    assert top["meta"]["truncated"] and [r["members"] for r in top["results"]] == [83894, 62754]
    assert all(r["filed"] is False for r in ask("list", "--not-filed")["results"])
    health = ask("industry", "health")["results"][0]
    assert health["published_total"] == 140916 and health["females"] == 106407
    assert "no_gender_provided" in ask("industry", "health", "--year", "2021")["results"][0]
    trend = ask("totals")
    assert trend["results"][-1]["measures"]["Number of union members at 1 March"] == "435,110" and "18.39%" in trend["meta"]["report_summary"]
    assert [r["year"] for r in ask("years")["results"]] == [2025, 2024, 2023, 2022, 2021]
    # One odd row is left out and named. Many odd rows, or a changed table, stop the answer.
    odd = ask("list", replies=edited(2025, ("83,894", "about 84k")))
    assert odd["meta"]["partial"] and "about 84k" in odd["meta"]["warnings"][0] and odd["results"][0]["members"] == 62754
    ask("list", expected=6, replies=edited(2025, ("N/R", "?")))
    ask("list", expected=6, replies=edited(2025, ("1 March 2025", "1 March 2024")))
    ask("industry", expected=6, replies=edited(2025, ("Males", "Other")))
    check_failures(main, ["union", "nurses"], PAGES, URL[2025])
    check_failures(main, ["years"], PAGES, INDEX)


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
