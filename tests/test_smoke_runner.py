import tempfile
import os
import unittest
from pathlib import Path
from unittest import mock


import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_smoke_tests  # noqa: E402
from run_smoke_tests import run_in_lane, run_one, smoke_command, uses_browser  # noqa: E402


class SmokeRunnerTests(unittest.TestCase):
    def make_skill(self, root: Path, script: str) -> Path:
        skill = root / "fixture-skill"
        (skill / "scripts").mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            """---
name: fixture-skill
description: "Fixture skill for smoke classification tests."
metadata:
  thecolab.health: "untested"
---

# Fixture skill
""",
            encoding="utf-8",
        )
        smoke = skill / "scripts" / "smoke_test.py"
        smoke.write_text("#!/usr/bin/env python3\n" + script, encoding="utf-8")
        return skill

    def test_summary_log_and_skips_are_redacted_before_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(Path(tmp),
                "import os\nprint('[SKIP] error ' + os.environ['SYNTHETIC_API_KEY'])\n"
                "print('Bearer synthetic-auth eyJfake.part.signature ?token=synthetic-query')\n")
            with mock.patch.dict(os.environ, {"SYNTHETIC_API_KEY": "FAKE-ARTIFACT-SECRET"}), \
                 mock.patch("run_smoke_tests.smoke_command", side_effect=lambda p: [sys.executable, str(p)]):
                result = run_one(skill, 10)
            for value in ("FAKE-ARTIFACT-SECRET", "synthetic-auth", "eyJfake.part.signature", "synthetic-query"):
                self.assertNotIn(value, result["log"])
                self.assertNotIn(value, " ".join(result["skips"]))
            self.assertIn("***", result["log"])

    def test_rate_limited_smokes_get_one_quiet_second_try(self) -> None:
        def result(skill, status, log, live=0):
            return {"skill": skill, "status": status, "log": log, "live_assertions": live}

        limited = result("shop", "gated", "[SKIP] network error: x rate-limited after 1 attempt(s)")
        others = [result("ok", "pass", "[PASS] live", 1), result("down", "gated", "[SKIP] HTTP 503"),
                  result("partly", "gated", "rate-limited", 2), result("bad", "fail", "rate-limited")]
        again = result("shop", "pass", "[PASS] live", 1)
        with mock.patch.object(run_smoke_tests, "run_in_lane", return_value=again) as run, \
             mock.patch.object(run_smoke_tests.time, "sleep") as pause:
            self.assertEqual(run_smoke_tests.retry_rate_limited(others, 9), others)
            pause.assert_not_called()
            self.assertEqual(run_smoke_tests.retry_rate_limited([limited, *others], 9), [*others, again])
        pause.assert_called_once_with(run_smoke_tests.RATE_LIMIT_PAUSE)
        run.assert_called_once_with(ROOT / "skills" / "shop", 9)

    def test_stores_on_a_shared_platform_run_in_turn_with_a_gap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for name, source in (("a", "URL = '/products.json'"), ("b", "URL = '/x'"), ("c", "# Shopify feed")):
                path = Path(tmp) / name
                (path / "scripts").mkdir(parents=True)
                (path / "scripts/cli.py").write_text(source, encoding="utf-8")
                paths.append(path)
            self.assertEqual(run_smoke_tests.smoke_groups(paths), [[paths[0], paths[2]], [paths[1]]])
            self.assertEqual(run_smoke_tests.smoke_groups(paths[1:2]), [[paths[1]]])
        with mock.patch.object(run_smoke_tests, "run_in_lane", side_effect=lambda path, _: {"skill": path.name}), \
             mock.patch.object(run_smoke_tests.time, "sleep") as pause:
            self.assertEqual(run_smoke_tests.run_group(paths, 9), [{"skill": n} for n in "abc"])
        self.assertEqual(pause.call_count, 2)

    def test_network_error_cannot_mask_a_fixture_parser_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp),
                "print('[FAIL] fixture parser rejected expected source row')\n"
                "print('network error calling live source')\n"
                "raise SystemExit(1)\n",
            )
            result = run_one(skill, 10)
            self.assertEqual(result["status"], "fail")

    def test_network_only_live_failure_is_gated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp),
                "print('[FAIL] live endpoint did not respond')\n"
                "print('network error calling live source')\n"
                "raise SystemExit(1)\n",
            )
            result = run_one(skill, 10)
            self.assertEqual(result["status"], "gated")

    def test_browser_launch_failure_is_hard_even_with_network_words(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp),
                "print('[FAIL] live search returns products')\n"
                "print('{\"error\": \"browser_launch_failed\", \"message\": \"TimeoutError: timed out\"}')\n"
                "raise SystemExit(1)\n",
            )
            result = run_one(skill, 10)
            self.assertEqual(result["status"], "fail")

    def test_browser_session_limit_skip_is_gated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp),
                "print('[PASS] fixture only the CloakBrowser exit-76 session limit skips')\n"
                "print('[SKIP] search: CloakBrowser concurrent-session limit reached (CloakBrowserLicenseError, exit 76)')\n",
            )
            result = run_one(skill, 10)
            self.assertEqual(result["status"], "gated")

    def test_live_assertion_failure_without_outage_is_hard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp),
                "print('[FAIL] live result omitted required source URL')\n"
                "raise SystemExit(0)\n",
            )
            result = run_one(skill, 10)
            self.assertEqual(result["status"], "fail")

    def smoke_result(self, stdout: str, stderr: str = "", code: int = 0) -> dict[str, object]:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp),
                f"import sys\nprint({stdout!r})\nprint({stderr!r}, file=sys.stderr)\nraise SystemExit({code})\n",
            )
            return run_one(skill, 10)

    # Trimmed from the nightly runs of 19 to 21 December 2026, all recorded as "gated".
    BROKEN_NIGHTLY_LOGS = {
        "comcom-connectivity-map: dead link": (
            "[PASS] fixture parser extracts annual report years\n"
            "[SKIP] providers returns provider workbook rows or fails closed on upstream error\n"
            '  "error": "dead_link",\n'
            '  "message": "HTTP 404 from https://www.comcom.govt.nz/assets/Uploads/Provider-List.xlsx"\n'
            "[PASS] providers flags unsupported map years", "", 0),
        "nz-mps-electorates: moved to a host the skill refuses": (
            '[SKIP] Parliament source unavailable: {"error": "source_unavailable", "message": '
            "\"outbound URL host is not in the declared allowlist: 'www.parliament.nz'\"}", "", 0),
        "class4-grants-nz: renamed column behind a fixture's network error": (
            "[PASS] fixture grant CSV money normalisation\n[PASS] live DIA society websites list",
            "class4-grants-nz: network error downloading grants CSV: blocked HTML response\n"
            "class4-grants-nz: unexpected grants CSV schema: missing required column(s): Amount_Granted_Final", 6),
        "nz-recycling-locator: real failure excused by another source's timeout": (
            "[PASS] live ecycle\n[FAIL] live branz: BRANZ ArcGIS features are missing\n[PASS] live crc\n"
            "[SKIP] tyrewise: network error: https://www.tyrewise.co.nz/ unavailable (read operation timed out)\n"
            "[PASS] live repair", "", 1),
    }

    def test_broken_skills_are_not_reported_as_gated(self) -> None:
        for name, (stdout, stderr, code) in self.BROKEN_NIGHTLY_LOGS.items():
            with self.subTest(name):
                self.assertEqual(self.smoke_result(stdout, stderr, code)["status"], "fail")

    def test_schema_exit_code_and_404_are_failures_without_a_status_line(self) -> None:
        for stderr, code in (("network error; see above", 6), ("network error calling x: HTTP 404 from x", 5)):
            with self.subTest(code=code):
                self.assertEqual(self.smoke_result("[PASS] fixture ok", stderr, code)["status"], "fail")

    def test_outage_detail_printed_before_the_failure_line_still_gates(self) -> None:
        result = self.smoke_result(
            "[PASS] fixture ok\n  stderr: https://x unavailable (network error: refused)\n"
            "[FAIL] facilities returns rows\n1 test(s) failed.", "", 1)
        self.assertEqual((result["status"], result["skip_causes"]), ("gated", ["unavailable"]))

    def test_failure_log_names_the_evidence(self) -> None:
        result = self.smoke_result(*self.BROKEN_NIGHTLY_LOGS["comcom-connectivity-map: dead link"])
        self.assertIn('error: broken, not blocked: "error": "dead_link"', str(result["log"]))
        self.assertEqual(result["skip_causes"], ["broken"])

    def test_skip_causes_separate_blocked_from_other_reasons(self) -> None:
        for line, cause in (
            ("[SKIP] FENZ unavailable: https://x blocked after 1 attempt(s) (bot-challenge interstitial)", "blocked"),
            ("[SKIP] Hansard redirected to bot-challenge host: outbound URL host is not in the declared "
             "allowlist: 'validate.perfdrive.com'", "blocked"),
            ("[SKIP] live datasets: upstream blocked or unavailable (exit 4)", "blocked"),
            ("[SKIP] live product: upstream http 429: https://x", "blocked"),
            ("[SKIP] Overpass fetch failed: HTTP 502 from https://x", "unavailable"),
            ("[SKIP] upstream unavailable", "unavailable"),
            ("[SKIP] requires EXAMPLE_API_KEY", "credential"),
            ("[SKIP] live projections probe: intentionally not run (54 MB download)", "other"),
        ):
            with self.subTest(line):
                result = self.smoke_result(line)
                self.assertEqual((result["status"], result["skip_causes"]), ("gated", [cause]))

    def test_blocked_run_without_a_skip_line_is_labelled_blocked(self) -> None:
        result = self.smoke_result("[PASS] fixture ok", "x: network error: https://x blocked after 1 attempt(s)", 4)
        self.assertEqual((result["status"], result["skip_causes"]), ("gated", ["blocked"]))

    def test_deliberate_fixture_errors_on_stderr_do_not_break_a_skip(self) -> None:
        result = self.smoke_result(
            "[PASS] fixture schema guard\n[SKIP] live check requires operator-supplied personal credentials",
            "error: unexpected Akahu /transactions response schema: expected object with items list",
        )
        self.assertEqual((result["status"], result["skip_causes"]), ("gated", ["credential"]))

    def test_schema_exit_in_one_check_is_not_excused_by_another_timeout(self) -> None:
        # geonet-nz's smoke prints each child's CalledProcessError and lets the
        # child's own stderr through; the withdrawn lookup exited 6 and Tilde timed out.
        result = self.smoke_result(
            "[PASS] fixture GeoNet GeoJSON feature normalisation\n"
            "[FAIL] live withdrawn quake lookup Command '['python3', 'cli.py', 'quake', 'x', '--json']' "
            "returned non-zero exit status 6.\n"
            "[FAIL] tilde latest WLGT water height Command '['python3', 'cli.py', 'tilde-latest']' "
            "timed out after 45 seconds",
            "geonet-nz: schema error: cannot tell whether x was withdrawn: unrecognised quality 'new'\n"
            "geonet-nz: upstream unavailable: The read operation timed out",
            1,
        )
        self.assertEqual(result["status"], "fail")
        self.assertIn("error: broken, not blocked:", str(result["log"]))

    def test_bot_challenge_exiting_4_is_gated_as_blocked(self) -> None:
        for stderr in ("bot-challenge interstitial", "access refused by the source"):
            with self.subTest(stderr):
                result = self.smoke_result("[FAIL] live earthquake fetch", stderr, 4)
                self.assertEqual((result["status"], result["skip_causes"]), ("gated", ["blocked"]))

    BLOCKED = "x: https://x blocked after 1 attempt(s) (bot-challenge interstitial)"

    def test_outage_does_not_excuse_another_failure(self) -> None:
        """Regression: any outage in the run, or exit 4, gated every failure in it."""
        blocked, missing = self.BLOCKED, "[FAIL] live result omitted required source URL"
        cases = {
            "unlabelled schema error above a skip": (
                "source schema error: missing coordinates\n[SKIP] other probe timed out", "", 4),
            "the same on stderr": ("[SKIP] other probe timed out", "source schema error: missing coordinates", 4),
            "another wording": ("parse error: missing coordinates\n[SKIP] other probe timed out", "", 4),
            "assertion, then a blocked skip": (f"{missing}\n[SKIP] list: {blocked}", "", 4),
            "blocked skip, then assertion": (f"[SKIP] list: {blocked}\n{missing}", "", 4),
            "blocked skip, detail on stderr": (f"[SKIP] other probe timed out\n{missing}", blocked, 4),
            "blocked failure first": (f"[FAIL] live list: {blocked}\n{missing}", "", 4),
            "blocked failure last": (f"{missing}\n[FAIL] live list: {blocked}", "", 1),
            "detail below the blocked failure": (f"[FAIL] live list\n  stderr: {blocked}\n{missing}", "", 4),
            "detail above the blocked failure": (f"  stderr: {blocked}\n[FAIL] live list\n{missing}", "", 4),
            "two failures, one error on stderr": (f"[FAIL] live list\n{missing}", blocked, 4),
            "blocked failure and an unlabelled error": (
                f"[FAIL] live list: {blocked}\nerror: response is missing coordinates", "", 4),
            "unlabelled blocked line and error": (f"{blocked}\nerror: response is missing coordinates", "", 4),
            "outage repeated below the failure it explains": (
                f"[FAIL] live rates: upstream unavailable\nnetwork error: rates timed out\n{missing}", "", 4),
            "error below the skip": ("[SKIP] other probe timed out\nparse error: missing coordinates", "", 4),
            "a fault with no error word": ("rows had no coordinates\n[SKIP] other probe timed out", "", 4),
            "one child error for two failed commands": (
                "[FAIL] a Command 'x' returned non-zero exit status 1.\n"
                "[FAIL] b Command 'y' returned non-zero exit status 1.", blocked, 1),
        }
        for name, (stdout, stderr, code) in cases.items():
            with self.subTest(name):
                result = self.smoke_result("[PASS] fixture ok\n" + stdout, stderr, code)
                self.assertEqual(result["status"], "fail", result["log"])
                self.assertRegex(str(result["log"]), "error: (no outage explains|broken, not blocked): ")

    def test_outage_that_explains_every_failure_stays_gated(self) -> None:
        blocked, refused = self.BLOCKED, "x: https://x unavailable (network error: refused)"
        cases = {
            "challenge alone": ("", blocked, 4, "blocked"),
            "challenge on stdout": (blocked, "", 4, "blocked"),
            "skip alone, exit 4": (f"[SKIP] list: {blocked}", "", 4, "blocked"),
            "each error above": (f"  {refused}\n[FAIL] a\n  {refused}\n[FAIL] b\n2 test(s) failed.", "", 1, "unavailable"),
            "each error below": (f"[FAIL] a\n  {refused}\n[FAIL] b\n  {refused}", "", 1, "unavailable"),
            "one child error each on stderr": (
                "[FAIL] a Command 'x' returned non-zero exit status 1.\n"
                "[FAIL] b Command 'y' returned non-zero exit status 1.", f"{refused}\n{refused}", 1, "unavailable"),
        }
        for name, (stdout, stderr, code, cause) in cases.items():
            with self.subTest(name):
                result = self.smoke_result("[PASS] fixture ok\n" + stdout, stderr, code)
                self.assertEqual(result["status"], "gated", result["log"])
                self.assertIn(cause, result["skip_causes"])

    def test_reported_live_failure_is_never_a_pass(self) -> None:
        result = self.smoke_result("[PASS] fixture ok\n[FAIL] live list: HTTP 503 from https://x", "", 0)
        self.assertEqual(result["status"], "gated")

    def test_runner_timeout_keeps_output_the_smoke_did_not_flush(self) -> None:
        for line in ("[FAIL] fixture parser rejected expected source row", "[FAIL] live result omitted its source URL"):
            with self.subTest(line), tempfile.TemporaryDirectory() as tmp:
                skill = self.make_skill(Path(tmp), f"import time\nprint({line!r})\ntime.sleep(30)\n")
                result = run_one(skill, 2)
                self.assertEqual(result["status"], "fail", result["log"])
                self.assertIn(line, str(result["log"]))

    def test_runner_timeout_keeps_a_fixture_failure_already_printed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp),
                "import sys, time\n"
                "print('[FAIL] fixture parser rejected expected source row', flush=True)\n"
                "print('partial detail', file=sys.stderr, flush=True)\n"
                "time.sleep(30)\n",
            )
            result = run_one(skill, 2)
        self.assertEqual(result["status"], "fail")
        self.assertIn("[FAIL] fixture parser rejected expected source row", str(result["log"]))
        self.assertIn("smoke timeout after 2s", str(result["log"]))

    def test_runner_timeout_alone_is_still_gated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp),
                "import time\nprint('[PASS] fixture ok', flush=True)\ntime.sleep(30)\n",
            )
            result = run_one(skill, 2)
        self.assertEqual((result["status"], result["skip_causes"]), ("gated", ["unavailable"]))

    def test_zero_assertion_success_is_untested(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(Path(tmp), "raise SystemExit(0)\n")
            result = run_one(skill, 10)
            self.assertEqual(result["status"], "untested")

    def test_untagged_legacy_pass_is_not_a_contract_assertion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(Path(tmp), "print('[PASS] search returned rows')\n")
            result = run_one(skill, 10)
            self.assertEqual(result["status"], "untested")
            self.assertEqual(result["contract_assertions"], 0)

    def test_incidental_live_word_is_not_a_live_assertion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp),
                "print('[PASS] command returns live rows or explicit blocked')\n",
            )
            result = run_one(skill, 10)
            self.assertEqual(result["status"], "untested")
            self.assertEqual(result["live_assertions"], 0)

    def test_skip_followed_by_wrapper_pass_does_not_become_live_assertion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp),
                "print('[SKIP] requires EXAMPLE_API_KEY')\n"
                "print('[PASS] live source returned rows')\n",
            )
            result = run_one(skill, 10)
            self.assertEqual(result["status"], "gated")
            self.assertEqual(result["live_assertions"], 0)

    def test_explicit_contract_after_skip_remains_meaningful(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp),
                "print('[SKIP] live source unavailable')\n"
                "print('[PASS] contract invalid input is rejected')\n",
            )
            result = run_one(skill, 10)
            self.assertEqual(result["status"], "gated")
            self.assertEqual(result["contract_assertions"], 1)

    def test_generic_live_summary_after_any_skip_is_not_live_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp),
                "print('[PASS] fixture parser retained source identifier')\n"
                "print('[SKIP] optional live command requires EXAMPLE_API_KEY')\n"
                "print('[PASS] live smoke assertions completed')\n",
            )
            result = run_one(skill, 10)
            self.assertEqual(result["status"], "gated")
            self.assertEqual(result["fixture_assertions"], 1)
            self.assertEqual(result["live_assertions"], 0)
            self.assertEqual(result["source_health"], "gated")

    def test_deterministic_passes_with_only_skipped_live_probes_are_gated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp),
                "print('[PASS] fixture parser retained source identifier')\n"
                "print('[PASS] contract CLI help declares commands')\n"
                "print('[SKIP] live probe intentionally skipped')\n",
            )
            result = run_one(skill, 10)
            self.assertEqual(result["status"], "gated")
            self.assertEqual(result["fixture_assertions"], 1)
            self.assertEqual(result["contract_assertions"], 1)
            self.assertEqual(result["live_assertions"], 0)
            self.assertEqual(result["source_health"], "gated")

    def test_explicit_fixture_pass_is_meaningful(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp), "print('[PASS] fixture parser retained identifier')\n"
            )
            result = run_one(skill, 10)
            self.assertEqual(result["status"], "pass")
            self.assertEqual(result["fixture_assertions"], 1)

    def test_explicit_unavailable_skip_is_gated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp), "print('[SKIP] source asset unavailable')\n"
            )
            result = run_one(skill, 10)
            self.assertEqual(result["status"], "gated")

    def test_fixture_failure_is_hard_even_if_script_exits_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp), "print('[FAIL] fixture parser shape changed')\n"
            )
            result = run_one(skill, 10)
            self.assertEqual(result["status"], "fail")

    def test_fixture_pass_describing_fail_closed_behaviour_is_not_a_failure(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp),
                "print('[PASS] fixture malformed input remains fail-closed')\n",
            )
            result = run_one(skill, 10)
            self.assertEqual(result["status"], "pass")

    def test_declared_skill_requirements_are_installed_with_uv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(
                Path(tmp), "print('[PASS] fixture dependency loaded')\n"
            )
            requirements = skill / "requirements.txt"
            requirements.write_text("example-package==1.0\n", encoding="utf-8")
            smoke = skill / "scripts" / "smoke_test.py"
            with mock.patch("run_smoke_tests.shutil.which", return_value="/usr/bin/uv"):
                command = smoke_command(smoke)
            self.assertEqual(
                command,
                [
                    "uv",
                    "run",
                    "--no-project",
                    "--with-requirements",
                    str(requirements),
                    "python",
                    str(smoke),
                ],
            )

    def test_browser_skills_are_detected_from_their_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.make_skill(Path(tmp), "print('[PASS] fixture ok')\n")
            self.assertFalse(uses_browser(skill))
            (skill / "scripts" / "cli.py").write_text(
                "from cloakbrowser import launch\n", encoding="utf-8"
            )
            self.assertTrue(uses_browser(skill))

    def test_browser_smokes_never_overlap_when_cloakbrowser_is_enabled(self) -> None:
        # Nightly 42416982995: 16 parallel workers shared one free CloakBrowser
        # seat and four browser skills failed at launch.
        import threading
        import time
        from concurrent.futures import ThreadPoolExecutor

        active = 0
        peak = 0
        guard = threading.Lock()

        def fake_run_one(skill_dir, timeout):
            nonlocal active, peak
            with guard:
                active += 1
                peak = max(peak, active)
            time.sleep(0.05)
            with guard:
                active -= 1
            return {"skill": skill_dir.name}

        with tempfile.TemporaryDirectory() as tmp:
            skills = []
            for index in range(4):
                skill = self.make_skill(Path(tmp) / str(index), "print('[PASS] fixture ok')\n")
                (skill / "scripts" / "cli.py").write_text("import cloakbrowser\n", encoding="utf-8")
                skills.append(skill)
            for enabled, expected_peak in (("1", 1), ("", 4)):
                active = peak = 0
                with mock.patch.dict(os.environ, {"COLAB_SMOKE_WITH_CLOAKBROWSER": enabled}), \
                     mock.patch.object(run_smoke_tests, "run_one", side_effect=fake_run_one):
                    with ThreadPoolExecutor(max_workers=4) as executor:
                        list(executor.map(lambda path: run_in_lane(path, 10), skills))
                self.assertEqual(peak, expected_peak, f"enabled={enabled!r}")


# A stand-in CloakBrowser that fails at launch the way the real 0.7 wrapper does.
FAKE_CLOAKBROWSER = '''
import os


class CloakBrowserLicenseError(RuntimeError):
    pass


MESSAGES = {
    "licence-76": "CloakBrowser Pro: session limit reached for your plan. Close another running session or upgrade your plan.",
    "licence-77": "CloakBrowser Pro: license key is invalid, expired, or missing.",
    "licence-78": "CloakBrowser Pro: could not reach license server (network error, timed out).",
}


def launch(*args, **kwargs):
    mode = os.environ["FAKE_CLOAKBROWSER_MODE"]
    if mode in MESSAGES:
        raise CloakBrowserLicenseError(MESSAGES[mode])
    if mode == "timeout":
        raise TimeoutError("Timed out after 30000ms: network error connecting to CDP")
    raise TypeError("launch() got an unexpected keyword argument 'timezone'")


async def launch_async(*args, **kwargs):
    return launch(*args, **kwargs)
'''

# Every outbound connection fails, so the smokes' non-browser checks report a
# network outage, as on a night when an upstream (eventfinda) blocks the runner.
NO_NETWORK_SITECUSTOMIZE = '''
import socket


def _refuse(*args, **kwargs):
    raise OSError("outbound connections disabled for this test")


socket.socket.connect = _refuse
socket.create_connection = _refuse
socket.getaddrinfo = _refuse
'''


class RealBrowserSmokeClassificationTests(unittest.TestCase):
    """Run the real nz-council and the-warehouse-nz smokes through run_one.

    Their CLIs report browser_launch_failed in a JSON payload on stdout. The runner
    must still see that marker and FAIL the skill when another check in the same smoke
    hit a network block; only the exit-76 session limit may end up gated.
    """

    HARD_FAILURES = ("licence-77", "licence-78", "api-break", "timeout")

    def run_real_smoke(self, skill: str, mode: str) -> dict[str, object]:
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "cloakbrowser"
            package.mkdir()
            (package / "__init__.py").write_text(FAKE_CLOAKBROWSER, encoding="utf-8")
            (Path(tmp) / "sitecustomize.py").write_text(NO_NETWORK_SITECUSTOMIZE, encoding="utf-8")
            environment = {
                "PYTHONPATH": tmp,
                "COLAB_SMOKE_USE_BROWSER": "1",
                "FAKE_CLOAKBROWSER_MODE": mode,
            }
            with mock.patch.dict(os.environ, environment), \
                 mock.patch.object(run_smoke_tests, "smoke_command", side_effect=lambda p: [sys.executable, str(p)]):
                return run_one(ROOT / "skills" / skill, 300)

    def test_council_launch_failure_fails_despite_unrelated_network_block(self) -> None:
        for mode in self.HARD_FAILURES:
            with self.subTest(mode=mode):
                result = self.run_real_smoke("nz-council", mode)
                log = str(result["log"])
                # The unrelated network failure is present, so only the marker keeps this a FAIL.
                self.assertRegex(log, run_smoke_tests.NETWORK_MARKER)
                self.assertEqual(result["status"], "fail", log[-1500:])
                self.assertIn("error: browser_launch_failed:", log)
                self.assertEqual(result["live_assertions"], 0)

    def test_council_session_limit_stays_gated(self) -> None:
        result = self.run_real_smoke("nz-council", "licence-76")
        log = str(result["log"])
        self.assertEqual(result["status"], "gated", log[-1500:])
        self.assertNotIn("browser_launch_failed:", log)
        self.assertTrue(any("exit 76" in skip for skip in result["skips"]), result["skips"])

    def test_warehouse_launch_failure_marker_reaches_the_log(self) -> None:
        for mode in self.HARD_FAILURES:
            with self.subTest(mode=mode):
                result = self.run_real_smoke("the-warehouse-nz", mode)
                log = str(result["log"])
                self.assertEqual(log.count("error: browser_launch_failed:"), 3, log[-1500:])
                self.assertEqual(result["status"], "fail", log[-1500:])

    def test_warehouse_session_limit_stays_gated(self) -> None:
        result = self.run_real_smoke("the-warehouse-nz", "licence-76")
        log = str(result["log"])
        self.assertEqual(result["status"], "gated", log[-1500:])
        self.assertNotIn("browser_launch_failed:", log)
        self.assertEqual(sum("exit 76" in skip for skip in result["skips"]), 3, result["skips"])


if __name__ == "__main__":
    unittest.main()
