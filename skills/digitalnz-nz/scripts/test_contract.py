#!/usr/bin/env python3
"""Deterministic contract and offline tests for digitalnz-nz."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import sys
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SKILL_DIR / "scripts"), str(SKILL_DIR.parents[1] / "lib")]

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402

SOURCE = json.loads((SKILL_DIR / "tests" / "fixtures" / "digitalnz.json").read_text(encoding="utf-8"))


def run(argv: list[str], reply=None) -> tuple[int, dict, list[dict]]:
    """Return exit code, JSON output and the query of each request."""
    sent: list[dict] = []

    def fetch(url, **_kwargs):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        sent.append(query)
        if isinstance(reply, Exception):
            raise reply
        if reply is not None:
            return copy.deepcopy(reply)
        if "/records/" in url:
            return copy.deepcopy(SOURCE["record"])
        return copy.deepcopy(SOURCE["papers"] if "facets" in query else SOURCE["search"])

    out = io.StringIO()
    with mock.patch.object(cli.json_reply, "fetch_json", side_effect=fetch), contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    return code, json.loads(out.getvalue()), sent


class DigitalNzTests(unittest.TestCase):
    def test_every_item_shows_rights_holder_and_link(self):
        code, data, _ = run(["newspapers", "suffrage", "--limit", "2"])
        self.assertEqual((code, data["meta"]["total_matches"], data["meta"]["truncated"]), (0, 1805, True))
        self.assertIn("NON-COMMERCIAL", data["meta"]["licence"])
        for item in data["results"]:
            self.assertTrue(item["usage"] and item["rights"] and item["holder"] and item["link"])
            self.assertTrue(item["source_link"].startswith("https://api.digitalnz.org/records/"))
        film = run(["search", "goodnight kiwi"], SOURCE["mixed"])[1]["results"][0]
        self.assertEqual(film["usage"], ["All rights reserved"])

    def test_missing_rights_are_unknown_not_free(self):
        reply = copy.deepcopy(SOURCE["mixed"])
        reply["search"]["results"][0].update(usage=[], rights=None)
        data = run(["search", "x"], reply)[1]
        self.assertEqual((data["results"][0]["usage"], data["results"][0]["rights"]), (["Unknown"], "not stated"))
        self.assertTrue(any("Unknown is not permission" in w for w in data["meta"]["warnings"]))

    def test_fulltext_only_when_sharing_is_allowed(self):
        data = run(["get", "10377952", "--fulltext"])[1]
        self.assertIn("womanhood suffrage", data["results"][0]["fulltext"])
        self.assertIn("read by a machine", data["meta"]["warnings"][-1])
        reply = copy.deepcopy(SOURCE["record"])
        reply["record"]["usage"] = ["All rights reserved"]
        data = run(["get", "1", "--fulltext"], reply)[1]
        self.assertIsNone(data["results"][0]["fulltext"])
        self.assertNotIn("womanhood suffrage feb", json.dumps(data))

    def test_names_are_resolved_before_searching(self):
        # DigitalNZ answers a wrong or lower-case name with zero results, not an error.
        code, _, sent = run(["newspapers", "suffrage", "--paper", "evening post"])
        self.assertEqual(code, 0)
        self.assertEqual(sent[-1]["and[collection][]"], ["Evening Post"])
        self.assertEqual(run(["newspapers", "x", "--paper", "star"])[2][-1]["and[collection][]"], ["Star"])  # exact beats partial
        self.assertEqual(run(["newspapers", "x", "--paper", "otago"])[0], 2)  # two papers
        code, data, sent = run(["newspapers", "x", "--paper", "Daily Planet"])
        self.assertEqual((code, len(sent)), (2, 1))
        self.assertIn("no paper called", data["error"]["message"])

    def test_filters_and_overseas(self):
        _, data, sent = run(["search", "kiwi", "--from", "1890", "--to", "1899", "--usage", "commercial"])
        self.assertEqual(sent[0]["and[year]"], ["[1890 TO 1899]"])
        self.assertEqual(sent[0]["and[usage][]"], ["Use commercially"])
        self.assertIn("Trove", sent[0]["without[content_partner][]"])
        self.assertTrue(any("Overseas" in w for w in data["meta"]["warnings"]))
        self.assertNotIn("without[content_partner][]", run(["search", "kiwi", "--include-overseas"])[2][0])
        for argv in (["search", " "], ["search", "x", "--limit", "101"], ["search", "x", "--page", "101"], ["search", "x", "--year", "1893", "--from", "1890"], ["search", "x", "--from", "1900", "--to", "1890"], ["search", "x", "--year", "0"], ["search", "x", "--to", "0"], ["search", "x", "--from", "0"], ["search", "x", "--year", "0", "--from", "1890"], ["search", "x", "--usage", "banana"], ["get", "abc"]):
            code, data, sent = run(argv)
            self.assertEqual((code, data["error"]["code"], sent), (2, 2, []), argv)

    def test_empty_newspaper_search_explains_coverage(self):
        data = run(["newspapers", "x", "--year", "1965"], {"search": {"result_count": 0, "results": [], "facets": {}}})[1]
        self.assertEqual(data["results"], [])
        self.assertTrue(any("does not mean Papers Past has none" in w for w in data["meta"]["warnings"]))

    def test_a_page_past_the_end_is_not_no_match(self):
        code, data, _ = run(["search", "x", "--limit", "5", "--page", "9"], {"search": {"result_count": 12, "results": [], "facets": {}}})
        self.assertEqual((code, data["results"], data["meta"]["total_matches"]), (0, [], 12))
        self.assertTrue(any("Page 9 is past the end" in w and "3 page(s)" in w for w in data["meta"]["warnings"]))

    def test_fails_closed(self):
        fetch = cli.nzfetch
        renamed = json.loads(json.dumps(SOURCE["search"]).replace('"usage"', '"use"'))
        for reply, expected in (
            (renamed, 6), ({"search": {"results": []}}, 6), ([], 6), ({"search": {"result_count": 9, "results": []}}, 6),
            (fetch.RateLimited("429", retry_after="60"), 4), (fetch.Blocked("403"), 4), (fetch.FetchError("HTTP 503"), 5),
            (fetch.FetchError("HTTP 400"), 6), (fetch.FetchError("HTTP 404"), 5),
        ):
            code, data, _ = run(["search", "x"], reply)
            self.assertEqual((code, data["error"]["code"], data["results"]), (expected, expected, []), reply)
        # Only a record address can be "not found"; a missing search address is a fault.
        code, data, _ = run(["get", "1"], fetch.FetchError("HTTP 404"))
        self.assertEqual((code, data["error"]["message"]), (2, "DigitalNZ has no record with that id"))
        for status in (404, 400):  # after a request to slow down, neither is an answer
            refused = fetch.FetchError(f"HTTP {status}")
            refused.asked_to_wait, refused.retry_after = True, "60"
            code, data, _ = run(["get", "1"], refused)
            self.assertEqual((code, data["results"]), (5, []))
        self.assertEqual(run(["facets", "x", "--by", "decade"], {"search": {"result_count": 9, "results": [], "facets": {}}})[0], 6)


def main() -> int:
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(DigitalNzTests))
    audit = run_contract_test(SKILL_DIR)
    return 0 if audit == 0 and result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
