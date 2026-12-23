#!/usr/bin/env python3
"""Deterministic contract and offline tests for nz-species."""
from __future__ import annotations

import contextlib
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

SOURCES = json.loads((SKILL_DIR / "tests" / "fixtures" / "sources.json").read_text(encoding="utf-8"))
REPORTS = [name.strip() for name in cli.snapshot()["reports"].values()]
ARTHURS_PASS = ["near", "--lat", "-42.94", "--lon", "171.56"]


def fake_fetch(url: str):
    if "/rest/reports/" in url:
        return REPORTS
    if "/rest/all-assessments/" in url:
        return SOURCES["kea"]
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    field = query["facet"][0]
    key = "vague" if "coordinateUncertaintyInMeters" in query else field
    values = SOURCES["facets"][key][int(query["facetOffset"][0]):]
    return {"count": 3016, "facets": [{"field": field, "counts": [{"name": n, "count": c} for n, c in values]}]}


def run(argv: list[str], fetch=fake_fetch) -> tuple[int, dict]:
    out = io.StringIO()
    with mock.patch.object(cli, "fetch", side_effect=fetch), contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    return code, json.loads(out.getvalue())


class SpeciesTests(unittest.TestCase):
    def test_status_is_live_and_copies_only_listed_fields(self):
        code, data = run(["status", "kea"])
        record = data["results"][0]
        self.assertEqual((code, record["status"], record["checked"]), (0, "Nationally Endangered", "live"))
        self.assertEqual([h["year_assessed"] for h in record["history"]], [2021, 2016])
        text = json.dumps(data)
        for secret in ("synthetic-extra", "private note", "synthetic note"):
            self.assertNotIn(secret, text)

    def test_names(self):
        self.assertEqual([t["species"] for t in cli.resolve("KĀKĀPŌ")[0]], ["Strigops habroptilus"])
        kea, others = cli.resolve("kea")
        self.assertEqual(len(kea), 1)  # not akeake or floerkeana
        self.assertTrue(others)
        self.assertEqual(len(cli.resolve("Petroica macrocephala")[0]), 5)  # every subspecies
        self.assertEqual(run(["status", "zzzz"])[0], 2)
        self.assertIn("kea", run(["status", "keaa"])[1]["error"]["message"])

    def test_a_miss_is_only_a_miss_in_the_copy(self):
        """Regression: a name NZTCS added after the copy was taken was reported as not in NZTCS."""
        newer = [*REPORTS, "Example group 2027 (Example et al. 2027)"]
        def down(url):
            raise cli.SkillError(5, "source unavailable")
        for fetch, said in ((fake_fetch, "same reports"), (lambda url: newer, "OUT OF DATE"), (down, "Could not check")):
            code, data = run(["status", "Exemplum novum"], fetch)
            message = data["error"]["message"]
            self.assertEqual(code, 2)
            self.assertIn(f"copy of NZTCS, taken {cli.snapshot()['exported_at'][:10]}", message)
            self.assertIn(said, message)
        # A species that is in the copy also says when a newer report may add subspecies.
        code, data = run(["status", "kea"], lambda url: newer if "/rest/reports/" in url else fake_fetch(url))
        self.assertEqual((code, data["results"][0]["checked"]), (0, "live"))
        self.assertIn("OUT OF DATE", data["meta"]["warnings"][0])
        # One assessment that can't be read does not hide that the list of matches may be short.
        failed = []
        def one_down(url):
            if "/rest/all-assessments/" in url and not failed:
                failed.append(url)
                raise cli.SkillError(5, "source unavailable")
            return newer if "/rest/reports/" in url else fake_fetch(url)
        code, data = run(["status", "Petroica macrocephala"], one_down)
        self.assertEqual((code, [r["checked"] == "live" for r in data["results"]].count(False)), (0, 1))
        self.assertTrue(any("OUT OF DATE" in w for w in data["meta"]["warnings"]), data["meta"])

    def test_live_failure_is_labelled(self):
        def down(url):
            raise cli.SkillError(5, "source unavailable")
        code, data = run(["status", "kea"], down)
        self.assertEqual(code, 0)
        self.assertTrue(data["results"][0]["checked"].startswith("copy taken"))
        self.assertIsNone(data["results"][0]["history"])
        self.assertIn("live check failed", data["meta"]["warnings"][0])
        code, data = run(["list", "--category", "extinct"], down)
        self.assertFalse(data["meta"]["matches_live_report_list"])
        renamed = json.loads(json.dumps(SOURCES["kea"]).replace("umbrellaCategory", "umbrella"))
        self.assertEqual(run(["status", "kea"], lambda url: renamed)[0], 6)
        self.assertEqual(run(["status", "kea"], lambda url: [])[0], 6)

    def test_one_unreadable_taxon_does_not_hide_the_others(self):
        """Regression: one assessment that could not be read ended the whole lookup with no results."""
        def changed(part, key, value):
            reply = json.loads(json.dumps(SOURCES["kea"]))
            for entry in reply:
                target = entry["assessment"]["model"]
                (target["category"] if part == "category" else target if part == "assessment" else entry["report"]["model"])[key] = value
            return reply
        for bad in ([], {"error": "server error"}, None, changed("category", "title", None), changed("category", "umbrellaCategory", " "),
                    changed("assessment", "populationTrend", "Declining"), changed("assessment", "category", None), changed("assessment", "qualifiers", ["DP"]),
                    changed("report", "yearAssessed", None), changed("report", "yearAssessed", "2021")):
            asked = []
            def fetch(url):
                if "/rest/all-assessments/" in url:
                    asked.append(url)
                    if len(asked) == 2:
                        return bad
                return fake_fetch(url)
            code, data = run(["status", "Petroica macrocephala"], fetch)
            self.assertEqual((code, [r["checked"] == "live" for r in data["results"]]), (0, [True, False, True, True, True]))
            failed = data["results"][1]
            self.assertTrue(failed["checked"].startswith("failed") and failed["name"])
            self.assertEqual({failed[k] for k in ("category", "status", "year_assessed", "report", "history")}, {None})
            self.assertTrue(any("NO STATUS GIVEN" in w for w in data["meta"]["warnings"]))
            text = io.StringIO()
            with contextlib.redirect_stdout(text):
                cli.show("status", data)
            self.assertIn("status unknown", text.getvalue())
        self.assertEqual(run(["status", "Petroica macrocephala"], lambda url: [])[0], 6)  # none could be read

    def test_a_missing_publication_year_is_said(self):
        reply = json.loads(json.dumps(SOURCES["kea"]))
        for entry in reply:
            entry["report"]["model"]["yearPublished"] = None
        code, data = run(["status", "kea"], lambda url: reply if "/rest/all-assessments/" in url else fake_fetch(url))
        self.assertEqual((code, data["results"][0]["checked"]), (0, "live"))
        self.assertTrue(any("no publication year" in w for w in data["meta"]["warnings"]), data["meta"])

    def test_unreadable_success_never_uses_the_copy(self):
        def status(body, content_type):
            def fetch_bytes(url, *, is_challenge, **_options):
                if is_challenge(body.decode()):
                    raise cli.nzfetch.Blocked(url)
                return body, content_type, url
            out = io.StringIO()
            with mock.patch.object(cli.nzfetch, "fetch_bytes", fetch_bytes), contextlib.redirect_stdout(out):
                code = cli.main(["status", "kākāpō", "--json"])
            return code, json.loads(out.getvalue())
        for body in (b"", b" \n", b"<html><h1>Down for maintenance</h1></html>", b"{", b"null", b"[]"):
            for content_type in ("text/html", "application/json", ""):
                code, data = status(body, content_type)
                self.assertEqual((code, data["results"]), (6, []), (body, content_type))
                self.assertNotIn("block", data["error"]["message"])
        code, data = status(b"<title>Access Denied</title>", "text/html")
        self.assertTrue(code == 0 and data["results"][0]["checked"].startswith("copy taken"))
        code, data = status(b"\xef\xbb\xbf" + json.dumps(SOURCES["kea"]).encode(), "text/html")  # real data, wrong label
        self.assertEqual((code, data["results"][0]["checked"]), (0, "live"))

    def test_list_counts_and_new_report_warning(self):
        code, data = run(["list", "--category", "Threatened", "--limit", "5"])
        self.assertEqual((code, data["meta"]["total_matches"], data["meta"]["truncated"]), (0, 1168, True))
        self.assertTrue(data["meta"]["matches_live_report_list"])
        newer = [r for r in REPORTS if not r.startswith("Birds")] + ["Birds 2026 (Example et al. 2027)"]
        _, data = run(["list", "--category", "nationally-critical", "--group", "birds"], lambda url: newer)
        self.assertFalse(data["meta"]["matches_live_report_list"])
        self.assertIn("OUT OF DATE", data["meta"]["warnings"][0])
        self.assertEqual(run(["list", "--category", "cuddly"])[0], 2)

    def test_near_hides_places_and_explains_counts(self):
        code, data = run([*ARTHURS_PASS, "--group", "birds"])
        rows = {r["species"]: r for r in data["results"]}
        self.assertEqual(code, 0)
        self.assertEqual(rows["Nestor notabilis"]["threat_status"][0]["status"], "Nationally Endangered")
        self.assertEqual(rows["Petroica macrocephala"]["common_name"], "tomtit")
        self.assertEqual(len(rows["Petroica macrocephala"]["threat_status"]), 5)
        self.assertIn("may not be inside", rows["Naultinus gemmeus"]["position_note"])
        self.assertIsNone(rows["Nestor notabilis"]["position_note"])
        self.assertEqual(data["meta"]["records_not_identified_to_species"], 34)
        for row in data["results"]:
            self.assertFalse({"latitude", "longitude", "locality", "key", "url"} & set(row))
        _, data = run([*ARTHURS_PASS, "--category", "threatened"])
        self.assertEqual([(r["species"], r["category_match"]) for r in data["results"]][-1], ("Petroica macrocephala", "some subspecies only"))

    def test_near_refuses_pinpoint_searches(self):
        for extra in (["--radius-km", "1"], ["--radius-km", "nan"], ["--since", "3000"], ["--since", "0"], ["--group", "lichens"]):
            self.assertEqual(run([*ARTHURS_PASS, *extra])[0], 2, extra)
        self.assertEqual(run(["near", "--lat", "51.5", "--lon", "0.1"])[0], 2)
        _, data = run(["near", "--lat", "-42.94321", "--lon", "171.56789"])
        self.assertEqual((data["meta"]["search"]["lat"], data["meta"]["search"]["lon"]), (-42.94, 171.57))
        self.assertNotIn("42.94321", json.dumps(data))

    def test_gbif_paging_and_format(self):
        def paged(url):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            start = int(query["facetOffset"][0])
            return {"count": 1500, "facets": [{"counts": [{"name": f"Name{n} example", "count": 1} for n in range(start, min(start + 1000, 1500))]}]}
        with mock.patch.object(cli, "fetch", side_effect=paged):
            self.assertEqual(len(cli.facet([], "scientificName")[1]), 1500)
        self.assertEqual(run(ARTHURS_PASS, lambda url: REPORTS if "nztcs" in url else {"total": 5})[0], 6)
        self.assertEqual(run(ARTHURS_PASS, lambda url: REPORTS if "nztcs" in url else {"count": 5, "facets": []})[0], 6)

    def test_only_get_requests_to_read_addresses(self):
        with mock.patch.object(cli.json_reply, "fetch_json", return_value=[]) as sent:
            cli.fetch("https://nztcs.org.nz/rest/all-assessments/1")
        self.assertEqual(sent.call_args.kwargs["method"], "GET")
        self.assertNotIn("data", sent.call_args.kwargs)
        source = (SKILL_DIR / "scripts" / "cli.py").read_text(encoding="utf-8")
        self.assertEqual((source.count("json_reply.fetch_json("), source.count("nzfetch.fetch_")), (1, 0))


def main() -> int:
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(SpeciesTests))
    audit = run_contract_test(SKILL_DIR)
    return 0 if audit == 0 and result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
