#!/usr/bin/env python3
"""Exercise the recognised inspection body register offline."""
import json
from pathlib import Path

import cli
from contract_test import audit_skill
from testkit import check_failures, entries, fixture, run, with_entries, with_paging

LIVE = ["list", "--equipment", "Cranes", "--country", "New Zealand"]


def check_fixtures() -> None:
    page = fixture("bodies.html")
    held = entries(page)
    data = run(["list"], page)
    assert data["meta"]["matched"] == 9 and not data["meta"]["partial"] and data["meta"]["register_date"] is None
    assert [r["country"] for r in data["results"]][:3] == ["New Zealand", "New Zealand", "China"]
    cranes = run(["list", "--equipment", "cranes", "--service", "in-service inspections", "--country", "new zealand"], page)
    assert len(cranes["results"]) == 1 and cranes["results"][0].pop("website").endswith("//www.3pi.co.nz")
    assert cranes["results"] == [{
        "organisation": "3PI – 3rd Party Inspections Limited", "equipment": ["Pressure equipment", "Cranes", "Pipelines"],
        "services": ["Fabrication", "In-service inspections"], "country": "New Zealand",
        "address": "2 Mary Muller Drive, Christchurch 8022"}]
    design = run(["list", "--service", "Design verification", "--country", "New Zealand"], page)["results"]
    assert [r["organisation"] for r in design] == ["Bureau Veritas (New Zealand) Ltd"] and design[0]["website"] is None
    assert run(["list", "bureau", "veritas"], page)["meta"]["matched"] == 2
    assert run(["list", "c&p"], page)["results"][0]["country"] == "Italy"
    empty = run(["list", "--equipment", "Passenger ropeways"], page)
    assert empty["results"] == [] and "No listed body" in empty["meta"]["no_match_note"]
    for bad in (["--equipment", "lifts"], ["--country", "Aotearoa"], ["--service", "x"], ["--limit", "1.5"]):
        run(["list", *bad], page, 2)
    optional = run(["list"], with_entries(page, [held[0].replace("Website:", ""), *held[1:]]))
    assert optional["meta"]["matched"] == 9 and not optional["meta"]["partial"]
    assert next(r for r in optional["results"] if "British Engineering" in r["organisation"])["website"] is None
    person = held[0].replace("Contact name:</div>\n<div>Not provided", "Contact name:</div>\n<div>Example Person")
    assert person != held[0] and "Example Person" not in json.dumps(run(["list"], with_entries(page, [person, *held[1:]])))
    odd = run(["list"], with_entries(page, [held[0].replace("Services:", "Work:"), *held[1:]]))["meta"]
    assert odd["partial"] and "British Engineering" in odd["skipped"][0] and odd["matched"] == 8
    run(["list"], page.replace("Equipment:", "Gear:"), 6)
    first = with_entries(page, [held[5].replace("accordion-", f"accordion-{n}-") for n in range(20)])
    pages = {cli.PATH: with_paging(first, 29, cli.PATH + "?start=20"), "?start=20": with_paging(page, 29)}
    assert run(["list", "--limit", "0"], pages)["meta"]["matched"] == 29
    pages["?start=20"] = with_paging(page, 31)
    short = run(["list"], pages)["meta"]
    assert short["partial"] and short["missing_count"] == 2 and short["truncated"]
    # WorkSafe holds one entry back from the first page and lowers that page's count. Nothing is missing.
    held_back = with_paging(with_entries(first, entries(first)[:19]), 28, cli.PATH + "?start=20")
    calm = run(["list"], {cli.PATH: held_back, "?start=20": with_paging(page, 29)})["meta"]
    assert calm["matched"] == 28 and not calm["partial"] and "28, 29" in calm["count_note"]
    broken = with_paging(page.replace("Services:", "Work:", 1), 29)
    few = run(["list"], {cli.PATH: held_back, "?start=20": broken})["meta"]
    assert few["partial"] and "27 different entries were read" in few["count_note"]
    # The same short page with no lower count has lost an entry.
    lost = run(["list"], {cli.PATH: held_back.replace("<strong>28", "<strong>29"), "?start=20": with_paging(page, 29)})["meta"]
    assert lost["partial"] and lost["missing_count"] == 1
    check_failures(["list"])


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixtures()
    report["checks"].append("source_fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
