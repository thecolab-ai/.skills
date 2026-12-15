#!/usr/bin/env python3
"""Synthetic, offline checks. The identifiers and field values are invented."""
import csv
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from cli import check, reference

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.entry = ["000-00-001-PWP", "Example work", "Synthetic supplier", "123.45", "2025-01-01"]
        self.award = ["Auckland Transport", "00000011", "000-00-001-PWP", "Not Awarded", "20260715"]
        self.notice = ["00000011", "No Winner", ""]

    def write(self, name, header, records):
        path = self.root / name
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(header.split("|"))
            writer.writerows(records)
        return path

    def compare(self, entries=None, awards=None, notices=None, prior=None, **kwargs):
        header = "Posting Agency|RFx ID|Reference Number|Award Type|Report Date"
        if prior:
            kwargs["previous"] = self.write("prior", header, prior)
        return check(self.write("register", "Reference|Title|Supplier|NZD|Created", [self.entry] if entries is None else entries),
                     self.write("snapshot", header, [self.award] if awards is None else awards),
                     self.write("notices", "RFx|Outcome|Award date if available", [self.notice] if notices is None else notices),
                     **kwargs)

    def test_normalise_only_recognised_codes(self):
        for ref in ["000-00-001 TPS", "000-00-001- tps", "000-00-001-TPS"]:
            self.assertEqual(reference(ref), "000-00-001-TPS")
        self.assertEqual(reference("000-00-001-GS-04"), "000-00-001-GS-04")
        for ref in ["", "000-00-001", "000-00-1-TPS", "000-00-001-TPS?", "00-00-001-PWP"]:
            self.assertIsNone(reference(ref))

    def test_pdf_hyphens_preserve_full_reference(self):
        self.entry[0] = "000\u201000\u2010001\u2010PWP"
        result = self.compare()
        self.assertEqual(result["counts"]["full_reference_matches"], 1)
        self.assertEqual(result["review"][0]["reason"], "check_stage_and_scope")
        self.assertEqual(reference("000-00-001-GS\u201004"), "000-00-001-GS-04")
        self.assertIsNone(reference("000-00-001\u2013PWP"))

    def test_pdf_hyphens_do_not_merge_lots(self):
        self.entry[0] = "000-00-001-PWP\u201004"
        self.award[2] = "000-00-001-PWP-05"
        result = self.compare()
        self.assertEqual(result["counts"]["full_reference_matches"], 0)
        self.assertEqual(result["review"][0]["reason"], "stem_only")

    def test_suffix_collision_is_separate(self):
        self.entry[0] = "000-00-001 TPS"
        result = self.compare()
        self.assertEqual(result["counts"]["full_reference_matches"], 0)
        self.assertEqual(result["review"][0]["reason"], "stem_only")

    def test_copies_collapse_without_exposing_values(self):
        result = self.compare(entries=[self.entry] * 2, awards=[self.award] * 2, notices=[self.notice] * 2)
        self.assertEqual(result["counts"]["collapsed_repeats"], 1)
        self.assertEqual(result["counts"]["check_stage_and_scope"], 1)
        for field in self.entry[1:]:
            self.assertNotIn(field, json.dumps(result))

    def test_reused_reference_does_not_force_a_join(self):
        other = self.entry.copy()
        other[1] = "Second lot"
        result = self.compare(entries=[self.entry, other])
        self.assertEqual([r["reason"] for r in result["review"]], ["reused_register_reference"])

    def test_ambiguous_keys_and_outcomes(self):
        for index, value, reason in [(1, "00000012", "multiple_rfx"), (3, "Awarded", "ambiguous_snapshot")]:
            other = self.award.copy()
            other[index] = value
            self.assertEqual(self.compare(awards=[other, self.award])["review"][0]["reason"], reason)
        for notice in [["00000011", "No Winner\nLater award recorded", ""],
                       ["00000011", "No Winner", "2025-01-01"]]:
            self.assertEqual(self.compare(notices=[notice])["review"][0]["reason"], "review_status")

    def test_prior_status_can_change(self):
        prior = self.award[:-1] + ["20260224"]
        self.award[3] = self.notice[1] = "Awarded"
        result = self.compare(prior=[prior])
        self.assertEqual(result["counts"]["changed_to_awarded"], 1)
        self.assertEqual(result["review"], [])
        with self.assertRaises(ValueError):
            self.compare(prior=[self.award])

    def test_bad_ids_and_scope(self):
        self.award[1] = "11"
        other = ["Other agency", "00000011"] + self.award[2:]
        result = self.compare(awards=[self.award, other])
        self.assertEqual(result["counts"]["current_excluded_identifiers"], 1)
        self.assertEqual(result["counts"]["full_reference_matches"], 0)
        self.assertEqual(self.compare(start=date(2025, 1, 2))["counts"]["distinct_entries"], 0)
        self.entry[0] = "000-00-001"
        self.assertEqual(self.compare()["counts"]["excluded_register_ids"], 1)

    def test_no_automatic_join_on_lot_or_rfx_reuse(self):
        lot = self.award.copy()
        lot[2] += "-04"
        self.assertEqual(self.compare(awards=[lot])["review"][0]["reason"], "stem_only")
        self.assertEqual(self.compare(awards=[lot, self.award])["review"][0]["reason"], "ambiguous_snapshot")

    def test_incomplete_and_conflicting_notices(self):
        self.assertEqual(self.compare(notices=[])["review"][0]["reason"], "review_status")
        both = [self.notice, [self.notice[0], "Awarded", ""]]
        self.assertEqual(self.compare(notices=both)["review"][0]["reason"], "review_status")
        self.entry[2] = "N/A"
        self.assertEqual(self.compare()["review"][0]["reason"], "incomplete_register")

    def test_ambiguous_previous(self):
        old = self.award[:-1] + ["20251201"]
        alternative = old.copy()
        alternative[1] = "00000012"
        self.award[3] = self.notice[1] = "Awarded"
        counts = self.compare(prior=[old, alternative])["counts"]
        self.assertEqual(counts["ambiguous_previous"], 1)
        self.assertNotIn("changed_to_awarded", counts)

    def test_schema_and_dates(self):
        for stamp in ["2026111", "20260230", ""]:
            with self.subTest(stamp=stamp), self.assertRaises(ValueError):
                self.compare(awards=[self.award[:-1] + [stamp]])
        with self.assertRaises(ValueError):
            self.compare(awards=[self.award, self.award[:-1] + ["20260401"]])
        with self.assertRaises(ValueError):
            self.compare(entries=[self.entry[:-1]])
        with self.assertRaises(ValueError):
            check(self.write("broken", "Reference|Title", []), FIXTURES / "awards.csv")

    def test_sample(self):
        result = check(FIXTURES / "register.csv", FIXTURES / "awards.csv", FIXTURES / "notices.csv")
        self.assertEqual(result["counts"]["full_reference_matches"], 2)
        self.assertEqual(result["counts"]["both_marked_awarded"], 1)
        self.assertEqual([r["reason"] for r in result["review"]], ["stem_only", "check_stage_and_scope"])


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ReferenceTests)
    result = unittest.TextTestRunner().run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    print(f"[PASS] fixture {result.testsRun} offline reference and outcome checks")
