#!/usr/bin/env python3
"""Regression: GeoNet marks withdrawn quakes quality=deleted; they are not real quakes."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
KAIKOURA = "2026p946277"  # M6.4, withdrawn by GeoNet on 17 December 2026


def load_cli():
    spec = importlib.util.spec_from_file_location("geonet_withdrawn_cli", SKILL / "scripts" / "cli.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class OfflineCase(unittest.TestCase):
    def setUp(self):
        self.cli = load_cli()
        self.feed = fixture("quakes-mmi3-2026-12-22.json")

    def run_cli(self, argv, responses=None):
        """Run main() offline; `responses` maps a URL substring to a payload."""
        def fetch(url, **_kwargs):
            for key, value in (responses or {"quake?": self.feed}).items():
                if key in url:
                    return value
            raise AssertionError(f"unexpected request {url}")
        out, err = io.StringIO(), io.StringIO()
        code = 0
        with mock.patch.object(self.cli.nzfetch, "fetch_json", side_effect=fetch), \
                mock.patch.object(sys, "argv", ["cli.py", *argv]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                self.cli.main()
            except SystemExit as exc:
                code = exc.code or 0
        return code, out.getvalue(), err.getvalue()

    def one(self, public_id):
        return {"type": "FeatureCollection", "features": [
            f for f in self.feed["features"] if f["properties"]["publicID"] == public_id]}


class WithdrawnQuakes(OfflineCase):
    def test_list_leaves_out_withdrawn_and_counts_them(self):
        code, out, _ = self.run_cli(["quakes", "--mmi", "3", "--limit", "100", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertNotIn(KAIKOURA, [q["public_id"] for q in payload["quakes"]])
        self.assertNotIn("deleted", [q["quality"] for q in payload["quakes"]])
        self.assertEqual(len(payload["quakes"]), 3)
        self.assertEqual(payload["withdrawn_left_out"], 2)
        self.assertEqual(payload["feed_events"], 5)

    def test_withdrawn_count_follows_the_magnitude_filter(self):
        _, out, _ = self.run_cli(["quakes", "--min-mag", "6", "--json"])
        payload = json.loads(out)
        self.assertEqual((payload["quakes"], payload["withdrawn_left_out"]), ([], 1))

    def test_human_list_says_how_many_were_left_out(self):
        _, out, _ = self.run_cli(["quakes"])
        self.assertNotIn(KAIKOURA, out)
        self.assertIn("2 withdrawn", out)

    def test_include_withdrawn_labels_them(self):
        _, out, _ = self.run_cli(["quakes", "--include-withdrawn", "--json"])
        payload = json.loads(out)
        self.assertEqual({q["public_id"]: q["withdrawn"] for q in payload["quakes"]}[KAIKOURA], True)
        self.assertEqual(payload["withdrawn_left_out"], 0)
        _, out, _ = self.run_cli(["quakes", "--include-withdrawn"])
        self.assertIn("WITHDRAWN", next(line for line in out.splitlines() if KAIKOURA in line))

    def test_direct_lookup_says_withdrawn(self):
        responses = {f"quake/{KAIKOURA}": self.one(KAIKOURA)}
        _, out, _ = self.run_cli(["quake", KAIKOURA], responses)
        self.assertIn("WITHDRAWN", out)
        _, out, _ = self.run_cli(["quake", KAIKOURA, "--json"], responses)
        payload = json.loads(out)
        self.assertIs(payload["withdrawn"], True)
        self.assertIn("withdrawn", payload["notice"])

    def test_direct_lookup_of_a_real_quake_is_not_withdrawn(self):
        _, out, _ = self.run_cli(["quake", "2026p957734", "--json"], {"quake/": self.one("2026p957734")})
        self.assertIs(json.loads(out)["withdrawn"], False)

    def test_missing_or_new_quality_value_fails_closed(self):
        for change in (lambda p: p.pop("quality"), lambda p: p.update(quality="retired")):
            feed = json.loads(json.dumps(self.feed))
            change(feed["features"][0]["properties"])
            code, out, err = self.run_cli(["quakes", "--json"], {"quake?": feed})
            self.assertEqual((code, out), (6, ""), err)

    def test_unknown_event_is_an_error_not_an_empty_answer(self):
        code, _, err = self.run_cli(["quake", "2026p999999"], {"quake/": {"type": "FeatureCollection", "features": []}})
        self.assertEqual(code, 5)
        self.assertIn("no event", err)


class FeltReports(OfflineCase):
    def felt(self, public_id, reports, *extra):
        return self.run_cli(["felt", public_id, *extra],
                            {f"quake/{public_id}": self.one(public_id), "intensity?": reports})

    def test_totals_and_strongest_locations(self):
        code, out, err = self.felt("2026p957734", fixture("felt-trimmed.json"), "--limit", "2", "--json")
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(payload["total_reports"], sum(r["reports"] for r in payload["reports_by_mmi"]))
        self.assertEqual((payload["locations_total"], len(payload["locations"])), (3, 2))
        self.assertIs(payload["withdrawn"], False)
        self.assertIn("time window", payload["notice"])

    def test_felt_for_withdrawn_event_says_so(self):
        _, out, _ = self.felt(KAIKOURA, fixture("felt-trimmed.json"))
        self.assertIn("WITHDRAWN", out)

    def test_no_reports_is_a_stated_zero(self):
        empty = {"type": "FeatureCollection", "features": [], "count_mmi": {}, "count": 0}
        code, out, _ = self.felt("2026p957734", empty)
        self.assertEqual(code, 0)
        self.assertIn("0 felt reports", out)

    def test_changed_or_inconsistent_totals_fail(self):
        for change in (lambda d: d.pop("count"), lambda d: d.update(count=999), lambda d: d.pop("count_mmi")):
            reports = fixture("felt-trimmed.json")
            change(reports)
            code, out, _ = self.felt("2026p957734", reports, "--json")
            self.assertEqual((code, out), (6, ""))


if __name__ == "__main__":
    unittest.main()
