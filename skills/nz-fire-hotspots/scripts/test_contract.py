#!/usr/bin/env python3
"""Offline contract and parser tests for nz-fire-hotspots."""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
import cli  # noqa: E402
import smoke_test  # noqa: E402
from contract_test import audit_skill  # noqa: E402

VIIRS = (SKILL / "tests" / "fixtures" / "viirs.csv").read_text(encoding="utf-8")
MODIS = (SKILL / "tests" / "fixtures" / "modis.csv").read_text(encoding="utf-8")
HEADER = VIIRS.splitlines()[0] + "\n"
NOW = datetime(2026, 12, 22, 2, 0, tzinfo=timezone.utc)


class FireHotspots(unittest.TestCase):
    def run_cli(self, *argv, now=NOW, **files):
        """Run main() offline; `files` replaces a satellite's CSV or raises an exception."""
        answers = {"noaa-20-viirs": VIIRS, "noaa-21-viirs": VIIRS, "modis": MODIS, **{k.replace("_", "-"): v for k, v in files.items()}}

        def fetch(url, **_kwargs):
            answer = next(value for key, value in answers.items() if key in url)
            if isinstance(answer, Exception):
                raise answer
            return answer

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return now

        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=fetch), mock.patch.object(cli, "datetime", Clock), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["detections", *argv])
        return code, out.getvalue(), err.getvalue()

    def data(self, *argv, **kwargs):
        code, out, _ = self.run_cli(*argv, "--json", **kwargs)
        payload = json.loads(out)
        self.assertEqual(code, payload.get("error", {}).get("code", 0))
        return payload

    def test_radius_uses_the_exact_distance(self):
        """Regression: distances were rounded to 0.1 km before the radius was applied."""
        for lat, radius, found in (("-43.445", "0.56", 1), ("-43.445", "0.55", 0), ("-43.44463", "0.52", 1), ("-43.44463", "0.5", 0)):
            payload = self.data("--satellite", "noaa-20", "--lat", lat, "--lon", "172.31482", "--radius-km", radius)
            self.assertEqual(payload["meta"]["detections_total"], found, (lat, radius))

    def test_keeps_new_zealand_only_and_says_not_confirmed(self):
        payload = self.data("--satellite", "noaa-20")
        self.assertEqual((payload["meta"]["detections_total"], payload["meta"]["satellites_checked"][0]["rows_in_file"]), (4, 5))
        self.assertTrue(all(166 < row["longitude"] < 179 for row in payload["results"]))
        self.assertIn("not a confirmed fire", payload["meta"]["notice"])
        _, out, _ = self.run_cli()
        self.assertIn("not a confirmed fire", out)

    def test_times_units_and_order(self):
        rows = self.data("--satellite", "noaa-20")["results"]
        self.assertEqual(rows, sorted(rows, key=lambda row: row["detected_at"], reverse=True))
        self.assertTrue(all(row["detected_at"].endswith("Z") and "fire_radiative_power_mw" in row for row in rows))
        self.assertIn("T02:00:00Z", {row["detected_at"][10:] for row in rows})  # source writes 0200

    def test_near_a_point_and_limit_keep_the_total(self):
        payload = self.data("--satellite", "noaa-20", "--lat", "-37.2", "--lon", "174.72", "--radius-km", "5", "--limit", "1")
        self.assertEqual((payload["meta"]["detections_total"], len(payload["results"])), (2, 1))
        self.assertLessEqual(payload["results"][0]["distance_km"], 5)

    def test_point_search_is_not_clipped_to_the_national_box(self):
        """Regression: a detection 6.7 km from -34.05,173.0 was dropped for lying north of 34 S."""
        north = VIIRS + "-33.99,173.0,330.0,0.4,0.4,2026-12-14,1320,N20,nominal,2.0NRT,290.0,5.0,N\n"
        payload = self.data("--satellite", "noaa-20", "--lat", "-34.05", "--lon", "173.0", "--radius-km", "10", noaa_20_viirs=north)
        self.assertEqual((payload["meta"]["detections_total"], payload["meta"]["partial"]), (1, False))
        self.assertEqual(payload["results"][0]["distance_km"], 6.7)
        # The nationwide search still keeps to the box.
        self.assertEqual(self.data("--satellite", "noaa-20", noaa_20_viirs=north)["meta"]["detections_total"], 4)

    def test_circle_past_the_file_edge_is_partial(self):
        payload = self.data("--satellite", "noaa-20", "--lat", "-37.5", "--lon", "178.5", "--radius-km", "150")
        self.assertTrue(payload["meta"]["partial"])
        self.assertIn("180 degrees", payload["meta"]["area_not_covered"])
        payload = self.data("--satellite", "noaa-20", "--lat", "-37.5", "--lon", "178.5", "--radius-km", "30")
        self.assertFalse(payload["meta"]["partial"])
        self.assertNotIn("area_not_covered", payload["meta"])

    def test_nothing_nearby_is_a_stated_zero_with_the_warning(self):
        payload = self.data("--lat", "-46.4", "--lon", "168.35")
        self.assertEqual((payload["meta"]["detections_total"], payload["meta"]["partial"]), (0, False))
        self.assertIn("does not mean no fire", payload["meta"]["notice"])

    def test_empty_file_is_a_dead_feed_not_zero_fires(self):
        """NASA's Suomi NPP files answer 200 with a header and no rows."""
        payload = self.data("--satellite", "noaa-20", noaa_20_viirs=HEADER)
        self.assertEqual((payload["error"]["code"], payload["results"]), (5, []))
        payload = self.data(noaa_21_viirs=HEADER)
        self.assertTrue(payload["meta"]["partial"])
        self.assertEqual(payload["meta"]["satellites_not_checked"][0]["satellite"], "noaa-21")

    def test_stale_file_is_refused(self):
        self.assertEqual(self.data(now=NOW + timedelta(days=3))["error"]["code"], 5)

    def test_file_with_nothing_from_the_window_is_not_a_complete_check(self):
        """Regression: a feed frozen 29 hours ago answered a 24-hour search as complete."""
        def feed(hours, where="-43.5,172.5"):
            seen = NOW - timedelta(hours=hours)
            return HEADER + f"{where},330.0,0.4,0.4,{seen:%Y-%m-%d,%H%M},N20,nominal,2.0NRT,290.0,5.0,N\n"
        here = ("--lat", "-43.5", "--lon", "172.5")
        for window, hours, code in (("24h", 29, 5), ("24h", 25, 5), ("24h", 23, 0), ("48h", 29, 0), ("48h", 37, 5), ("7d", 37, 5)):
            payload = self.data(*here, "--satellite", "noaa-20", "--window", window, noaa_20_viirs=feed(hours))
            self.assertEqual(payload.get("error", {}).get("code", 0), code, (window, hours))
        # A healthy second satellite must not hide the frozen one.
        payload = self.data(*here, noaa_20_viirs=feed(29), noaa_21_viirs=feed(1, "-31.0,150.0"))
        self.assertEqual((payload["meta"]["partial"], payload["results"]), (True, []))
        self.assertEqual([gap["satellite"] for gap in payload["meta"]["satellites_not_checked"]], ["noaa-20"])

    def test_changed_or_cut_off_files_fail(self):
        cases = (VIIRS.replace("frp", "power", 1), VIIRS.rstrip("\n")[:-25], VIIRS.replace("2026-12-14", "14/12/2026"),
                 VIIRS.replace("-37.", "-937."), "<html>maintenance</html>")
        for text in cases:
            self.assertEqual(self.data("--satellite", "noaa-20", noaa_20_viirs=text)["error"]["code"], 6, text[:60])

    def assert_schema_fails_smoke(self, cli_result, satellite):
        done = subprocess.CompletedProcess([], *cli_result)
        out = io.StringIO()
        with mock.patch.object(smoke_test.subprocess, "run", return_value=done), contextlib.redirect_stdout(out):
            self.assertEqual(smoke_test.probe_live(), 1)
        self.assertIn(f"[FAIL] live FIRMS files: schema_failure on {satellite}", out.getvalue())

    def test_schema_failure_takes_precedence_over_outage_in_either_order(self):
        malformed = VIIRS.replace("frp", "power", 1)
        outage = cli.nzfetch.FetchError("down")
        for broken_feed, first, second in (("noaa-20", malformed, outage), ("noaa-21", outage, malformed)):
            with self.subTest(broken_feed=broken_feed):
                result = self.run_cli("--json", noaa_20_viirs=first, noaa_21_viirs=second)
                payload = json.loads(result[1])
                schema_error = f"FIRMS {broken_feed} file has changed; missing columns: frp"
                self.assertEqual((result[0], payload["error"]["code"]), (6, 6))
                self.assertIn(schema_error, payload["error"]["message"])
                self.assertEqual(payload["meta"]["satellites_not_checked"], [
                    {"satellite": satellite, "source_url": cli.source_url(satellite, "24h"),
                     **({"code": 6, "error": schema_error} if satellite == broken_feed else {"code": 5, "error": "network error: down"})}
                    for satellite in sorted(cli.DEFAULT_SATELLITES, key=lambda name: name != broken_feed)
                ])
                self.assert_schema_fails_smoke(result, broken_feed)

    def test_schema_failure_fails_smoke_when_another_feed_is_healthy(self):
        result = self.run_cli("--json", "--limit", "3", noaa_20_viirs=VIIRS.replace("frp", "power", 1))
        payload = json.loads(result[1])
        self.assertEqual(result[0], 0)
        self.assertTrue(payload["meta"]["partial"])
        self.assertEqual(payload["meta"]["satellites_not_checked"], [
            {"satellite": "noaa-20", "source_url": cli.source_url("noaa-20", "24h"), "code": 6, "error": "FIRMS noaa-20 file has changed; missing columns: frp"}
        ])
        self.assert_schema_fails_smoke(result, "noaa-20")

    def run_smoke(self, **feeds):
        """Return real CLI responses from offline fixtures, or simulate a subprocess timeout."""
        responses = {}
        for satellite in cli.DEFAULT_SATELLITES:
            fixture = feeds.get(satellite)
            if fixture is not subprocess.TimeoutExpired:
                options = {satellite.replace("-", "_") + "_viirs": fixture} if fixture is not None else {}
                responses[satellite] = self.run_cli("--satellite", satellite, "--limit", "3", "--json", **options)

        def run(argv, *, timeout, **_kwargs):
            self.assertEqual(argv.count("--satellite"), 1)
            self.assertGreater(timeout, 0)
            satellite = argv[argv.index("--satellite") + 1]
            if satellite not in responses:
                raise subprocess.TimeoutExpired(argv, timeout)
            return subprocess.CompletedProcess(argv, *responses[satellite])

        out = io.StringIO()
        with mock.patch.object(smoke_test.subprocess, "run", side_effect=run) as probe, contextlib.redirect_stdout(out):
            code = smoke_test.probe_live()
        self.assertCountEqual(
            [call.args[0][call.args[0].index("--satellite") + 1] for call in probe.call_args_list],
            cli.DEFAULT_SATELLITES,
        )
        return code, out.getvalue()

    def test_smoke_schema_failure_survives_the_other_feed_timing_out(self):
        malformed = VIIRS.replace("frp", "power", 1)
        for broken_feed, stalled_feed in (("noaa-20", "noaa-21"), ("noaa-21", "noaa-20")):
            with self.subTest(broken_feed=broken_feed):
                code, out = self.run_smoke(**{broken_feed: malformed, stalled_feed: subprocess.TimeoutExpired})
                self.assertEqual(code, 1)
                self.assertIn(f"[FAIL] live FIRMS files: schema_failure on {broken_feed}", out)
                self.assertIn(f"[SKIP] live FIRMS files: {stalled_feed}", out)
                self.assertNotIn("[PASS]", out)

    def test_smoke_fails_on_http_404_or_410_even_with_a_healthy_feed(self):
        for status in (404, 410):
            with self.subTest(status=status):
                dead_link = cli.nzfetch.FetchError(f"HTTP {status} from {cli.source_url('noaa-20', '24h')}")
                code, out = self.run_smoke(**{"noaa-20": dead_link})
                self.assertEqual(code, 1)
                self.assertIn("[FAIL] live FIRMS files:", out)
                self.assertIn(f"HTTP {status}", out)
                self.assertNotIn("[PASS]", out)

                partial = self.run_cli("--limit", "3", "--json", noaa_20_viirs=dead_link)
                self.assertEqual(partial[0], 0)
                with mock.patch.object(smoke_test.subprocess, "run", return_value=subprocess.CompletedProcess([], *partial)):
                    outcome, detail = smoke_test.probe_satellite("noaa-20")
                self.assertEqual(outcome, "FAIL")
                self.assertIn(f"HTTP {status}", detail)

    def test_smoke_fails_on_an_empty_or_frozen_feed(self):
        for dead, diagnostic in (
            (HEADER, "the file is empty"),
            (VIIRS.replace("2026-12-2", "2026-11-2"), "the feed is out of date"),
        ):
            for feed in cli.DEFAULT_SATELLITES:
                with self.subTest(feed=feed, diagnostic=diagnostic):
                    code, out = self.run_smoke(**{feed: dead})
                    self.assertEqual(code, 1, out)
                    self.assertIn(f"[FAIL] live FIRMS files: {feed}: {diagnostic}", out)
                    self.assertNotIn("[SKIP]", out)
                    self.assertNotIn("[PASS]", out)

    def test_smoke_passes_when_both_feeds_are_healthy(self):
        self.assertEqual(self.run_smoke(), (0, "[PASS] live FIRMS files\n"))

    def test_smoke_skips_when_a_feed_has_a_transient_outage(self):
        outage = cli.nzfetch.FetchError("HTTP 503 from FIRMS")
        for second in (None, outage, subprocess.TimeoutExpired):
            with self.subTest(second=second):
                code, out = self.run_smoke(**{"noaa-20": outage, "noaa-21": second})
                self.assertEqual(code, 0)
                self.assertIn("[SKIP] live FIRMS files: noaa-20", out)
                self.assertIn("HTTP 503", out)
                if second is not None:
                    self.assertIn("[SKIP] live FIRMS files: noaa-21", out)
                self.assertNotIn("[PASS]", out)
                self.assertNotIn("[FAIL]", out)

    def test_mixed_outages_keep_every_cause_in_either_order(self):
        """Regression: the message named one satellite, the code came from the other, and the retry time was lost."""
        limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        stale = VIIRS.replace("2026-12-2", "2026-11-2")
        answers = []
        for order in (("noaa-20", "noaa-21"), ("noaa-21", "noaa-20")):
            payload = self.data("--satellite", order[0], "--satellite", order[1], noaa_20_viirs=limited, noaa_21_viirs=stale)
            self.assertEqual((payload["error"]["code"], payload["error"]["retry_after"]), (4, "120"))
            self.assertEqual(payload["meta"]["source_url"], cli.source_url("noaa-20", "24h"))
            answers.append(payload["error"])
            gaps = {gap["satellite"]: gap for gap in payload["meta"]["satellites_not_checked"]}
            self.assertEqual((gaps["noaa-20"]["retry_after"], gaps["noaa-21"]["code"]), ("120", 5))
            self.assertIn("out of date", gaps["noaa-21"]["error"])
        self.assertEqual(answers[0], answers[1])
        self.assertIn("429", answers[0]["message"])
        self.assertIn("noaa-21: the feed is out of date", answers[0]["message"])

    def test_the_longest_wait_wins_even_from_an_outage(self):
        """Regression: a 503 asking for 15 minutes was lost, so callers were told 2."""
        down = cli.nzfetch.FetchError("HTTP 503")
        down.status, down.retry_after = 503, "900"
        limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        payload = self.data(noaa_20_viirs=down, noaa_21_viirs=limited)
        self.assertEqual((payload["error"]["code"], payload["error"]["retry_after"]), (4, "900"))
        self.assertIn("retry after: 900", self.run_cli(noaa_20_viirs=down, noaa_21_viirs=limited)[2])

    def test_error_cites_the_file_that_was_asked_for(self):
        payload = self.data("--satellite", "noaa-21", "--window", "48h", noaa_21_viirs=cli.nzfetch.FetchError("down"))
        self.assertEqual(payload["meta"]["source_url"], cli.source_url("noaa-21", "48h"))

    def test_blocked_and_down(self):
        self.assertEqual(self.data(noaa_20_viirs=cli.nzfetch.Blocked("403"), noaa_21_viirs=cli.nzfetch.Blocked("403"))["error"]["code"], 4)
        self.assertEqual(self.data("--satellite", "modis", modis=cli.nzfetch.FetchError("down"))["error"]["code"], 5)

    def test_modis_columns(self):
        row = self.data("--satellite", "modis")["results"][0]
        self.assertTrue(row["confidence"].isdigit() and row["brightness_kelvin"] > 250)

    def test_geojson(self):
        code, out, _ = self.run_cli("--bbox", "166,-47,179,-40", "--format", "geojson", "--satellite", "noaa-20")
        payload = json.loads(out)
        self.assertEqual((code, payload["type"], len(payload["features"])), (0, "FeatureCollection", 2))
        self.assertGreater(payload["features"][0]["geometry"]["coordinates"][0], 166)
        self.assertIn("notice", payload["meta"])

    def test_bad_input(self):
        for argv in (("--lat", "-43"), ("--lat", "-33.8", "--lon", "151.2"), ("--lat", "nan", "--lon", "174"), ("--radius-km", "5"),
                     ("--bbox", "150,-40,170,-30"), ("--lat", "-43", "--lon", "172", "--bbox", "171,-44,173,-42"), ("--window", "30d"),
                     ("--satellite", "suomi"), ("--limit", "0"), ("--lat", "-43", "--lon", "172", "--radius-km", "nan")):
            self.assertEqual(self.data(*argv)["error"]["code"], 2, argv)


def main() -> int:
    result = audit_skill(SKILL)
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(FireHotspots))
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + outcome.testsRun
    result["checks"].append("hotspot_fixtures")
    result["errors"].extend(f"{case.id()}: {trace.strip().splitlines()[-1]}" for case, trace in outcome.failures + outcome.errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
