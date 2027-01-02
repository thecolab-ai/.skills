#!/usr/bin/env python3
"""Offline checks of the medicine rules, topics and errors."""
import json
from pathlib import Path

import cli
import customs
from contract_test import audit_skill
from fake_site import ask, check_failures, read

SITE = {cli.URL: read("page.html"), customs.SITEMAP: read("sitemap.xml")}


def edited(old: str, new: str, count: int = -1) -> dict:
    page = SITE[cli.URL].decode()
    assert old in page, old
    return {**SITE, cli.URL: page.replace(old, new, count).encode()}


def check_fixtures() -> int:
    data = ask("rules", site=SITE)
    heads = [row["heading"] for row in data["results"]]
    assert heads == ["Medicines", "Prescription medicines", "When to declare prescription medicine",
                     "Controlled drugs - Declare", "Pseudoephedrine - Declare"]
    declare = data["results"][2]
    assert declare["under"] == ["Medicines", "Prescription medicines"]
    assert "if any of the following apply:\n- the prescription medicine was obtained outside of New Zealand and you have more " \
           "than three months supply (or six months of oral contraceptives)" in declare["text"]
    controlled = data["results"][3]
    # Nested alternatives stay under the line they belong to.
    assert "- bring no more than one month of supply.\n- bring either of the following:\n  - a copy of your prescription\n" \
           "  - a letter from your doctor confirming both of these:\n    - you are being treated" in controlled["text"]
    assert controlled["links"][0]["url"].endswith("/medicines-control/controlled-drugs")
    meta = data["meta"]
    assert (meta["page_updated"], meta["sitemap_modified"], meta["latest_data"]) == (
        "2025-07-09T03:05", "2026-12-18T02:40:21Z", "2026-12-18")
    assert "2025-07-09" in meta["notes"][-1]

    def topic(name, site=SITE):
        return [row["heading"] for row in ask("rules", name, site=site)["results"]]
    assert topic("prescription") == heads[1:3] and topic("controlled") == heads[3:4]
    assert topic("pseudoephedrine") == heads[3:]
    assert topic("traditional") == ["Risk items - Declare", "Endangered species items - Restricted"]
    # The page does name pseudoephedrine as a controlled drug, so no note may deny it.
    named = ask("rules", "pseudoephedrine", site=SITE)
    assert "containing pseudoephedrine are controlled drugs" in named["results"][1]["text"]
    assert any(note.startswith("Apart from medicines containing pseudoephedrine") for note in named["meta"]["notes"])
    # A new part is still shown, and a topic that has gone is an error rather than an empty answer.
    extra = edited("<h4>Pseudoephedrine - Declare", "<h4>Insulin</h4><p>New rule.</p><h4>Pseudoephedrine - Declare")
    assert [r["text"] for r in ask("rules", site=extra)["results"] if r["heading"] == "Insulin"] == ["New rule."]
    gone = edited("Pseudoephedrine - Declare", "Cold medicine")
    ask("rules", site=gone, code=6)
    ask("rules", "pseudoephedrine", site=gone, code=6)
    assert topic("controlled", gone) == heads[3:4]
    ask("rules", site=edited('__label">Medicines<', '__label">Health items<'), code=6)
    ask("rules", site=edited("What you can and can&#x27;t bring </h1>", "Page moved </h1>"), code=6)
    for args in (("insulin",), ("",), ("controlled", "extra")):
        ask("rules", *args, site=SITE, code=2)

    # The sitemap is only a second date: without it the rules still come back, and the gap is said.
    alone = ask("rules", site={**SITE, customs.SITEMAP: customs.nzfetch.FetchError("timed out")})
    assert len(alone["results"]) == 5 and alone["meta"]["latest_data"] == "2025-07-09"
    assert "could not be read" in alone["meta"]["notes"][-1]
    assert "gives no change date" in ask("rules", site={**SITE, customs.SITEMAP: b"<urlset></urlset>"})["meta"]["notes"][-1]
    undated = ask("rules", site={**edited("Page updated:", "Updated"), customs.SITEMAP: b"<urlset></urlset>"})
    assert "latest_data" not in undated["meta"] and "gives no date" in undated["meta"]["notes"][-1]
    return check_failures("rules", site=SITE, url=cli.URL)


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
