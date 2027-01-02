#!/usr/bin/env python3
"""Offline checks of nz-legislation-accountability against trimmed copies of the agencies' pages."""
import json

import cli
import common
from contract_test import audit_skill
from harness import SKILL, ask, bad, check_outages, fixture, good

STATEMENT = cli.HEALTH + "/cas-healthy-futures-pae-ora-eligibility-regulations-2026"
ANALYSIS = cli.HEALTH + "/health-offensive-trades-removal-order-2026-0"
T_STATEMENT = "https://www.treasury.govt.nz/publications/cas/predator-free-2050"
T_ANALYSIS = "https://www.treasury.govt.nz/publications/sua/predator-free-2050"


def check_fixtures() -> None:
    pages = {cli.DIA: fixture("dia.html"), cli.HEALTH: fixture("health.html"), cli.TREASURY: fixture("treasury.html")}
    empty = "<html><body><h1>Regulatory documents</h1><div>Displaying 0 - 0 of 0 results</div></body></html>"
    zero = good(["list", "--agency", "health"], {cli.HEALTH: empty})
    assert zero["results"] == [] and not zero["meta"]["partial"]
    bad(["list", "--agency", "health"], {cli.HEALTH: empty.replace("0 of 0", "0 of 73")}, 6)
    bad(["list", "--agency", "treasury"], {cli.TREASURY: pages[cli.TREASURY].replace("<time", "<span")}, 6)
    mixed = common.read("<html><body><table><tr><th>Finding</th><td><p>None</p></td></tr></table></body></html>")
    assert cli.blocks(mixed.root) == [{"kind": "table row", "text": "Finding | None"}]
    every = good(["list"], pages)
    assert every["meta"]["records_read"] == 25 and not every["meta"]["partial"], every["meta"]["skipped"]
    assert [part["accountability_documents"] for part in every["meta"]["coverage"]] == [15, 4, 6]
    health = every["meta"]["coverage"][1]
    assert health["published_total"] == 73 and health["other_document_types"] == 11 and health["oldest_listed"] == "2025-06-17"

    # The three kinds of document are kept apart, also where two share a title.
    fees = good(["search", "citizenship", "fees"], pages)["results"]
    assert {item["document_type"] for item in fees} == set(cli.TYPES.values())
    assert all(item["date"] == "2026-08" and item["format"] == "PDF" for item in fees)  # DIA prints months only
    trades = good(["search", "offensive trades"], pages)["results"]
    assert len(trades) == 2 and len({item["document_type"] for item in trades}) == 2 and trades[0]["date"] == "2026-08-13"
    reasons = good(["list", "--type", "reasons"], pages)["results"]
    assert [item["title"] for item in reasons] == ["Minister Statement of Reasons: Citizenship (Fees) Amendment Regulations 2026"]
    relative = good(["search", "Online Casino", "--type", "statement"], pages)["results"][0]
    assert relative["url"].startswith("https://www.dia.govt.nz/diawebsite.nsf/Files/")

    # A month counts when any of its days can fall in the asked dates.
    late = good(["list", "--from", "2026-09-15"], pages)["results"]
    assert {item["date"] for item in late} == {"2026-10", "2026-09", "2026-09-29"}
    assert good(["list", "--agency", "treasury", "--to", "2026-08-13"], pages)["meta"]["matches"] == 2
    none = good(["search", "fisheries"], pages)
    assert none["results"] == [] and none["meta"]["matches"] == 0 and len(none["meta"]["coverage"]) == 3
    assert good(["list", "--limit", "3"], pages)["meta"]["more_available"]

    # One blocked or changed agency leaves the others, and is named.
    for reply in (common.nzfetch.Blocked("403"), "<html><body>New site</body></html>"):
        partial = good(["list"], {**pages, cli.TREASURY: reply})["meta"]
        assert partial["partial"] and partial["skipped"][0]["agency"] == "The Treasury" and partial["records_read"] == 19
    code, text = ask(["list"], {**pages, cli.TREASURY: reply}, text=True)
    assert code == 0 and "PARTIAL ANSWER" in text and "The Treasury" in text
    down = {url: common.nzfetch.FetchError("timed out") for url in pages}
    bad(["list"], down, 5)
    # Odd records are named too.
    odd = pages[cli.DIA].replace("Minister Statement of Reasons", "Letter")
    assert good(["list", "--agency", "dia"], {cli.DIA: odd})["meta"]["skipped"][0]["reason"] == "unknown document type"
    short = pages[cli.HEALTH].replace("1 - 15 of 73", "1 - 16 of 73")
    assert good(["list", "--agency", "health"], {cli.HEALTH: short})["meta"]["partial"]
    undated = pages[cli.TREASURY].replace("28 Aug 2026", "soon", 1)
    assert good(["list", "--agency", "treasury"], {cli.TREASURY: undated})["meta"]["skipped_count"] == 1

    # A document page gives the agency's own words, its number and its dates.
    pages = {STATEMENT: fixture("health-statement.html"), ANALYSIS: fixture("health-analysis.html"),
             T_STATEMENT: fixture("treasury-statement.html"), T_ANALYSIS: fixture("treasury-analysis.html")}
    one = good(["read", STATEMENT], pages)["results"][0]
    assert (one["regulatory_id"], one["published"], one["finalised"]) == ("REG-1929", "2026-09-29", "2026-09-09")
    assert any("identified no inconsistencies" in part["text"] for part in one["text"]) and len(one["files"]) == 1
    analysis = good(["read", ANALYSIS], pages)["results"][0]
    assert analysis["document_type"] == cli.TYPES["analysis"] and analysis["regulatory_id"] == "REG-2302"
    assert [part["text"] for part in analysis["text"]].count("Inconsistency identified?") > 5
    treasury = good(["read", T_STATEMENT], pages)["results"][0]
    assert (treasury["regulatory_id"], treasury["published"], treasury["finalised"]) == ("REG-2231", "2026-08-13", "2026-07-28")
    assert treasury["text"][0] == {"kind": "heading", "text": "Statement of Review"}
    only_file = good(["read", T_ANALYSIS], pages)["results"][0]
    assert not only_file["text_available"] and only_file["text"] == [] and only_file["files"] and only_file["note"]
    bad(["read", "https://www.dia.govt.nz/diawebsite.nsf/Files/x.pdf"], {}, 7, "browser")
    bad(["read", STATEMENT], {STATEMENT: pages[STATEMENT].replace("Consistency accountability statement", "Regulatory impact statement")}, 7)
    for url in ("https://example.org/x", cli.HEALTH, cli.TREASURY, STATEMENT + "?page=1", "http" + STATEMENT[5:],
                "https://www.treasury.govt.nz/publications/search"):
        bad(["read", url], {}, 2)
    for args in (["list", "--agency", "transport"], ["list", "--type", "ris"], ["search", " "], ["search", "REG-1929"],
                 ["list", "--from", "2026-13-01"], ["list", "--from", "2026-09-02", "--to", "2026-09-01"], ["list", "--limit", "0"]):
        bad(args, {}, 2)
    for agency, (url, _) in cli.LISTS.items():
        check_outages(["list", "--agency", agency], url)
    check_outages(["read", STATEMENT], STATEMENT)


if __name__ == "__main__":
    check_fixtures()
    audit = audit_skill(SKILL)
    print(json.dumps(audit, indent=2, ensure_ascii=False))
    raise SystemExit(0 if audit["ok"] else 1)
