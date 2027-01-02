#!/usr/bin/env python3
"""Offline checks of nz-dia-releases against trimmed copies of the two DIA pages."""
import json

import cli
import common
from contract_test import audit_skill
from harness import SKILL, ask, bad, check_outages, fixture, good


def check_fixtures() -> None:
    pages = {cli.OIA: fixture("oia.html"), cli.PROACTIVE: fixture("proactive.html")}
    every = good(["latest", "--limit", "500"], pages)
    assert {record["type"] for record in every["results"]} == set(cli.TYPES)
    assert not every["meta"]["partial"] and every["meta"]["latest_data"] == "2026-12-14"

    # The printed reference and the file's own name are kept apart, as published.
    assert good(["ref", "2526-056"], pages)["results"] == []
    assert good(["ref", "2627-0537"], pages)["meta"]["matches"] == 1
    row = good(["ref", "2526-0568"], pages)["results"][0]
    assert row["date"] == "2026-12-14" and "OIA-2627-0568" in row["files"][0]["url"]
    assert row["files"][0]["url"].startswith("https://www.dia.govt.nz/diawebsite.nsf/Files/")
    assert good(["ref", "2627-0547"], pages)["results"][0]["files"] == [
        {"label": "2627-0537 2627-0547",
         "url": "https://www.dia.govt.nz/diawebsite.nsf/Files/OIA-Releases-2026/$file/OIA-2627-00537.pdf"}]
    assert good(["ref", "2425-0735"], pages)["meta"]["matches"] == 1  # printed as "2425 0735"

    # Impossible dates and missing links stay visible, with a note.
    odd = good(["ref", "2223-0613"], pages)["results"][0]
    assert odd["date"] is None and odd["date_published_as"] == "30/03/3023" and odd["note"]
    assert "no working link" in good(["ref", "2223-0493"], pages)["results"][0]["note"]
    since = good(["latest", "--type", "oia", "--from", "2010-01-01"], pages)
    assert since["meta"]["undated_matches_left_out"] == 2

    # Briefings carry a period, whatever its spelling, and no file.
    briefing = good(["search", "Standard", "Annual", "Review", "--type", "briefing"], pages)["results"][0]
    assert briefing["period_end"] == "2026-12-04" and briefing["files"] == [] and briefing["portfolio"] == "Internal Affairs"
    april = good(["latest", "--type", "briefing", "--from", "2025-04-01", "--to", "2025-04-30"], pages)["results"]
    assert april and all(record["period_start"] == "2025-04-01" for record in april)  # printed "1 Apil 2025"
    schools = good(["latest", "--portfolio", "education"], pages)
    assert {record["portfolio"] for record in schools["results"]} == {"Education"} and "oia" not in schools["meta"]["searched"]

    # Nothing found is an answer. More than the limit is said.
    none = good(["search", "zebra", "crossing"], pages)
    assert none["results"] == [] and none["meta"]["matches"] == 0 and not none["meta"]["partial"]
    few = good(["latest", "--limit", "2"], pages)["meta"]
    assert few["returned"] == 2 and few["more_available"]

    # One damaged row is named and the rest still answer.
    broken = pages[cli.OIA].replace("Evaluation of Projects and Programmes in 2025/26", "")
    partial = good(["latest", "--type", "oia"], {cli.OIA: broken})
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1 and partial["results"]
    code, text = ask(["latest", "--type", "oia"], {cli.OIA: broken}, text=True)
    assert code == 0 and "PARTIAL ANSWER" in text and cli.OIA in text and "NZ" in text

    bad(["latest", "--type", "oia"], {cli.OIA: pages[cli.OIA].replace("Request detail", "Summary")}, 6, "not found")
    bad(["latest", "--type", "release"], {cli.PROACTIVE: pages[cli.PROACTIVE].replace("Briefing titles", "Lists")}, 6)
    bad(["latest", "--portfolio", "Fisheries"], pages, 2, "not listed", "Local Government")
    for args in (["latest", "--type", "oia", "--portfolio", "Racing"], ["latest", "--from", "1/2/2026"], ["search", " "],
                 ["latest", "--from", "2026-02-01", "--to", "2026-01-01"], ["latest", "--limit", "0"], ["ref", "abc"],
                 ["latest", "--type", "paper"], ["search", "x", "--portfolio", ""]):
        bad(args, pages, 2)
    check_outages(["latest", "--type", "oia"], cli.OIA)
    assert not common.matches("AI", "Aide memoire") and common.matches("passport", "Passports Act")


if __name__ == "__main__":
    check_fixtures()
    audit = audit_skill(SKILL)
    print(json.dumps(audit, indent=2, ensure_ascii=False))
    raise SystemExit(0 if audit["ok"] else 1)
