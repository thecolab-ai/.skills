#!/usr/bin/env python3
"""Fixture checks for the guidance and rule readers, then bounded live checks."""
from unittest.mock import patch

import cli
import rules_table
from harness import call, failures, fixture, live, offline, text

SLUGS = {"india": "new-zealand-india-free-trade-agreement", "eu": "new-zealand-european-union-free-trade-agreement",
         "cptpp": "comprehensive-and-progressive-trans-pacific-partnership-cptpp-agreement"}
REPLIES = {cli.DIRECTORY: fixture("directory.html"), "annex-3-b-product": fixture("eu-annex-pages.pdf"),
           "cptpp-annex-3-d-product": fixture("cptpp-annex-pages.pdf"), **{slug: fixture(k + ".html") for k, slug in SLUGS.items()}}


def check_guidance():
    with offline(REPLIES) as asked:
        code, data = call("agreements")
        assert code == 0 and len(data["results"]) == 19 and data["meta"]["latest_data"] == "2022-12-08T13:46+13:00"
        code, data = call("evidence", "India")
        body = "\n".join(r["text"] for r in data["results"])
        assert code == 0 and data["meta"]["latest_data"] == "2026-10-19T15:00+13:00"
        assert "- Self-declaration is not available at this stage." in body and "Certificate of Origin" in body
        assert any(r["heading"] == "Information for importers" for r in data["results"])
        assert "WiseTech Global (NZ)" in data["results"][-1]["text"] and "0800" not in body
        assert "What is a HS code?" in data["meta"]["headings_left_out"]
        code, data = call("evidence", "india", "--about", "self‑declare")
        assert code == 0 and [r["under"] for r in data["results"]] == ["Certificates of Origin"]
        code, data = call("evidence", "india", "--about", "submarines")
        assert code == 0 and data["results"] == [] and data["meta"]["matched"] == 0
        assert "No section on this page" in text("evidence", "india", "--about", "submarines")
        note = call("evidence", "eu")[1]["meta"]["note"]
        assert "last updated this page on 2024-04-30" in note
        for name in ("atlantis", "singapore malaysia", "agreement"):
            before = len(asked)
            code, data = call("evidence", name)
            assert code == 2 and "new-zealand-india-free-trade-agreement" in data["error"]["message"] and len(asked) == before + 1
    rows = [{"title": t["title"], "name": t["url"].rsplit("/", 1)[1]} for t in cli.customs_page.page(
        fixture("directory.html").decode(), cli.DIRECTORY)["tiles"]]
    for name, part in (("eu", "european"), ("UK", "kingdom"), ("uae", "emirates"), ("china", "zealand-china"), ("hong kong", "hong-kong"),
                       ("cptpp", "cptpp"), ("rcep", "rcep"), ("aanzfta", "aanzfta"), ("cer", "anzcerta"), ("korea", "korea"),
                       ("singapore", "singapore"), ("thailand", "thailand"), ("p4", "trans-pacific-strategic"), ("taiwan", "further"),
                       ("gsp", "ldc"), ("pacer plus", "pacer"), ("sparteca", "sparteca"), ("new-zealand-india-free-trade-agreement", "india")):
        assert part in cli.choose(name, rows)["name"], name


def check_rules():
    with patch.object(rules_table, "MINIMUM", 10), offline(REPLIES) as asked:
        code, data = call("rules", "eu", "0810.50.00.00A")
        row, = data["results"]
        assert code == 0 and data["meta"]["hs_code_used"] == "081050" and data["meta"]["latest_data"] == "2024-03-27"
        assert row["hs"] == "08.01-08.14" and row["pdf_page"] == 2 and row["chapter"].startswith("Chapter 8 Edible fruit")
        assert row["rules"] == [{"goods": None, "rule": "Production in which all the materials of Chapter 8 used are wholly obtained"}]
        assert row["url"].endswith("#page=2")
        row, = call("rules", "eu", "6109")[1]["results"]
        assert [p["goods"][:8] for p in row["rules"]] == ["– Obtain", "– Others"] and "within annual quotas" in row["footnotes"][0]
        assert row["rules"][1]["rule"].count("\n") == 2
        assert "wholly obtained[1]" in call("rules", "eu", "0303.54")[1]["results"][0]["rules"][0]["rule"]
        row, = call("rules", "cptpp", "0307.49")[1]["results"]
        assert row["rules"][0]["rule"].startswith("A change to a good of subheading 0307.49 from any other")
        assert row["rules"][0]["rule"].count("No change in tariff classification") == 2
        row, = call("rules", "cptpp", "8407.34")[1]["results"]
        assert row["hs"] == "8407.33-8407.34" and row["footnotes"][0].startswith("See also Appendix 1")
        # Two rows for one heading, and a code without a row.
        assert [r["hs"] for r in call("rules", "eu", "0712")[1]["results"]] == ["0701.10-0712.39", "0712.90"]
        code, data = call("rules", "eu", "7777")
        assert code == 0 and not data["results"] and "not evidence that no rule applies" in data["meta"]["note"]
        asked.clear()
        for bad in ("81", "abcd", "08105"):
            assert call("rules", "eu", bad)[0] == 2 and not asked
        code, data = call("rules", "india", "0810")
        assert code == 2 and "EU and CPTPP" in data["error"]["message"]
    with offline(REPLIES):
        assert call("rules", "eu", "0810")[0] == 6  # a short table is a broken one
    with patch.object(rules_table, "MINIMUM", 10), offline({**REPLIES, "annex-3-b-product": fixture("eu-annex-pages.pdf")[:4000]}):
        assert call("rules", "eu", "0810")[0] == 6


def check_eu_code_shapes():
    expected = {
        "2303.10": ("23.02.10-2303.10", "Example milling rule"),
        "3303": ("3303", "Example perfume rule"),
        "3304.99": ("3304-33.07", "Example cosmetics rule"),
        "3302.90": ("3302.90", "Example heading rule"),
    }
    with patch.object(rules_table, "MINIMUM", 10), offline(REPLIES):
        actual = {}
        for lookup in expected:
            code, data = call("rules", "eu", lookup)
            assert code == 0, data
            actual[lookup] = [(r["hs"], r["rules"]) for r in data["results"]]
        assert actual == {lookup: [(hs, [{"goods": None, "rule": rule}])]
                          for lookup, (hs, rule) in expected.items()}, actual


def check_malformed_eu_code():
    cell = rules_table.cell

    def malformed(*args):
        return [text.replace("3304 -33.07", "3304 33.07") for text in cell(*args)]

    with patch.object(rules_table, "MINIMUM", 10), patch.object(rules_table, "cell", side_effect=malformed), offline(REPLIES):
        code, data = call("rules", "eu", "3304.99")
        assert code == 6 and "unexpected code text" in data["error"]["message"], data


def check_failures():
    failures("agreements")
    failures("rules", "eu", "0810")
    with offline({"": fixture("india.html")[:-40]}):
        assert call("agreements")[0] == 6
    assert call("evidence", "")[0] == 2 and call("evidence")[0] == 2


def check_offline():
    for page in (b"<html><main><h1>Service unavailable</h1></main></html>",
                 fixture("india.html").replace(b"</main>", b'<a href="?page=2" rel="next">Next</a></main>')):
        with offline({**REPLIES, SLUGS["india"]: page}):
            assert call("evidence", "india", "--about", "origin")[0] == 6
    check_guidance()
    check_rules()
    check_eu_code_shapes()
    check_malformed_eu_code()
    check_failures()


def india(data):
    assert any("Certificate of Origin" in r["text"] for r in data["results"]) and data["meta"]["latest_data"]


def kiwifruit(data):
    assert data["meta"]["documents"][0]["rules_read"] > 250
    assert "wholly obtained" in data["results"][0]["rules"][0]["rule"]


def main():
    check_offline()
    print("[PASS] fixtures: agreement names, guidance, rule tables, empty answers and failures")
    return live([("India proof of origin", ("evidence", "india"), india), ("EU rule for kiwifruit", ("rules", "eu", "0810.50"), kiwifruit)])


if __name__ == "__main__":
    raise SystemExit(main())
