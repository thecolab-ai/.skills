#!/usr/bin/env python3
"""Deterministic contract and offline tests for nzqa-qualifications."""
from __future__ import annotations

import contextlib
import io
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SKILL_DIR / "scripts"), str(SKILL_DIR.parents[1] / "lib")]

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402


def page(name: str) -> str:
    return (SKILL_DIR / "tests" / "fixtures" / f"{name}.html").read_text(encoding="utf-8")


def run(argv: list[str], *pages, encoding: str = "utf-8") -> tuple[int, dict, list[str]]:
    replies, sent = list(pages), []

    def fetch(url, **_kwargs):
        sent.append(url)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply.encode(encoding), "text/html", url

    out = io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    return code, json.loads(out.getvalue()), sent


class QualificationTests(unittest.TestCase):
    def fails(self, expected, argv, *pages):
        code, data, _ = run(argv, *pages)
        self.assertEqual((code, data["error"]["code"], data["results"]), (expected, expected, []), argv)

    def test_search(self):
        code, data, sent = run(["search", "plumbing", "--level", "4"], page("search"))
        first, second = data["results"][:2]
        self.assertEqual((code, first["number"], first["credits"], first["provider_count"]), (0, "2661", "125 - 135", 5))
        self.assertEqual((second["provider_count"], second["provider"]), (1, "New Zealand Institute of Skills and Technology"))
        self.assertIn("q=plumbing", sent[0])  # `query` returns 200 with no results
        self.assertIn("lvl=4", sent[0])

    def test_unstated_provider_is_not_zero(self):
        # Live on 2026-12-22, search left the cell blank for 2624, whose own page names a provider.
        row = "New Zealand Institute of Skills and Technology"
        self.assertIn(row, page("search"))
        code, data, _ = run(["search", "plumbing"], page("search").replace(row, ""))
        self.assertEqual((code, data["results"][1]["provider_count"], data["results"][1]["provider"]), (0, None, None))
        listing = "<h1>Qualification organisation list</h1>"
        for words, count, note in (("No organisations currently offer this qualification.", 0, "lists no organisation"), ("", None, "does not say")):
            detail = re.sub(r"(Education Organisation</td>\s*<td>).*?(</td>)", rf"\1{words}\2", page("qualification"), flags=re.S)
            self.assertNotIn("13 Organisations", detail)
            self.assertEqual(run(["get", "2660"], detail)[1]["results"][0]["provider_count"], count)
            code, data, _ = run(["providers", "2660"], listing, detail)
            self.assertEqual((code, data["results"]), (0, []))
            self.assertIn(note, data["meta"]["warnings"][0])

    def test_first_200_only_is_reported(self):
        data = run(["search", "business"], page("search-capped"))[1]
        self.assertEqual((data["meta"]["total_matches"], data["meta"]["truncated"]), (399, True))
        self.assertIn("only the first", data["meta"]["warnings"][0])

    def test_no_match_is_not_a_broken_page(self):
        code, data, _ = run(["search", "zzzz"], "<div>No current qualifications match the criteria specified.</div>")
        self.assertEqual((code, data["results"], data["meta"]["total_matches"]), (0, [], 0))
        self.fails(6, ["search", "zzzz"], "<html>Something else</html>")
        self.fails(6, ["search", "plumbing"], page("search").replace("Credits", "Points"))
        self.fails(6, ["search", "plumbing"], '<div class="net">7 qualifications found</div>')
        self.fails(6, ["search", "plumbing", "--status", "expiring"], page("search"))

    def test_get(self):
        code, data, _ = run(["get", "2660"], page("qualification"))
        record = data["results"][0]
        self.assertEqual((code, record["level"], record["credits"], record["provider_count"], record["next_review"]), (0, "3", "60", 13, "November 2029"))
        self.assertNotIn("click on", record["employment_pathways"])
        self.fails(6, ["get", "2661"], page("qualification"))  # a different qualification came back
        blank = page("qualification").replace("New Zealand Certificate in Plumbing, Gasfitting and Drainlaying (Level 3)", "")
        self.fails(2, ["get", "99999"], blank)  # NZQA answers an unknown number with an empty form
        self.fails(6, ["get", "2660"], "<html></html>")
        self.assertIn("selectedItemKey=0077", run(["get", "77"], page("qualification"))[2][0])
        self.assertIn("selectedItemKey=CN0617", run(["get", "cn0617"], page("qualification"))[2][0])
        self.fails(2, ["get", "plumbing"])

    def test_providers(self):
        code, data, _ = run(["providers", "2660"], page("providers"))
        self.assertEqual(code, 0)
        self.assertEqual(data["results"][1]["trading_as"], "Western Institute of Technology at Taranaki")
        blank = page("qualification").replace("New Zealand Certificate in Plumbing, Gasfitting and Drainlaying (Level 3)", "")
        self.fails(2, ["providers", "99999"], "<h1>Qualification organisation list</h1>", blank)
        # The register says 13 providers but the list is empty: that is a fault, not "nobody offers it".
        self.fails(6, ["providers", "2660"], "<h1>Qualification organisation list</h1>", page("qualification"))
        self.fails(6, ["providers", "2660"], re.sub(r"<td\b.*</td>", "", page("providers"), flags=re.S), page("qualification"))  # titled, but no names

    def test_provider_answer_cites_the_page_it_came_from(self):
        listing = "<h1>Qualification organisation list</h1>"
        for words, count in (("Fixture Training Ltd", 1), ("No organisations currently offer this qualification.", 0)):
            detail = re.sub(r"(Education Organisation</td>\s*<td>).*?(</td>)", rf"\1{words}\2", page("qualification"), flags=re.S)
            code, data, sent = run(["providers", "2660"], listing, detail)
            self.assertEqual((code, len(data["results"]), len(sent)), (0, count, 2))
            self.assertEqual(data["meta"]["source_url"], f"{cli.DETAIL}?selectedItemKey=2660")
        data = run(["providers", "2660"], page("providers"))[1]
        self.assertEqual(data["meta"]["source_url"], f"{cli.PROVIDERS}?qual=2660")

    def test_standard_status_and_replacement(self):
        code, data, _ = run(["standards", "20257"], page("standards"))
        record = data["results"][0]
        self.assertEqual((code, len(data["results"]), record["status"], record["replaced_by"], record["level"]), (0, 1, "expired", [30789], 3))
        self.assertEqual(data["meta"]["latest_data"], "2026-12-21")
        data = run(["standards", "beekeeping", "--current"], page("standards"))[1]
        self.assertEqual([r["number"] for r in data["results"]], [30797, 30802])
        self.fails(2, ["standards", "99999"], page("standards"))

    def test_replacement_direction(self):
        note = "This unit standard was replaced by unit standard 30788."
        for text, expected in (
            ("This achievement standard replaced unit standard 8944.", []),  # it is the replacement
            ("Replaced by unit standards 29395 and 29454.".lower(), [29395, 29454]),
            ("This standard has been replaced by AS91462.", [91462]),
            ("This unit standard and unit standard 28975 were replaced by 32009. This unit standard replaced unit standards 24619 and 24638.", [32009]),
        ):
            rows = cli.parse_standards(page("standards").replace(note, text))[0]
            self.assertEqual(next(r for r in rows if r["number"] == 20254)["replaced_by"], expected, text)

    def test_standards_fail_closed(self):
        self.fails(6, ["standards", "beekeeping"], "<html></html>")
        self.fails(6, ["standards", "beekeeping"], page("standards").replace("itemId", "code"))
        self.fails(6, ["standards", "beekeeping"], "<a>600 Assessment Standards (x)</a>" + page("standards"))
        self.assertEqual(run(["standards", "zzzz"], '<a name="standards"></a><p>No standards found</p>')[1]["results"], [])
        self.fails(4, ["standards", "beekeeping"], cli.nzfetch.Blocked("403"))
        self.fails(5, ["standards", "beekeeping"], cli.nzfetch.FetchError("HTTP 503"))
        self.assertEqual(run(["search", "plumbing"], page("search").replace("Drainlaying", "Whānau").replace("ā", "é"), encoding="cp1252")[0], 0)


def main() -> int:
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(QualificationTests))
    audit = run_contract_test(SKILL_DIR)
    return 0 if audit == 0 and result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
