#!/usr/bin/env python3
"""Deterministic fixture and repository contract tests for data-govt-nz."""
from __future__ import annotations

import contextlib
import copy
import importlib.util
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
FIXTURES = SKILL_DIR / "tests" / "fixtures"
CLI_PATH = Path(__file__).with_name("cli.py")
SMOKE_PATH = Path(__file__).with_name("smoke_test.py")

sys.path.insert(0, str(REPO_ROOT / "lib"))
from contract_test import run_contract_test  # noqa: E402


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


CLI = load_module("data_govt_nz_contract_cli", CLI_PATH)
SAMPLES = json.loads((FIXTURES / "ckan-samples.json").read_text(encoding="utf-8"))


class DataGovtNzContractTests(unittest.TestCase):
    def invoke_cli(self, argv: list[str], payload=None, side_effect=None) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        fetch_kw = {"side_effect": side_effect} if side_effect is not None else {"return_value": copy.deepcopy(payload)}
        with (
            mock.patch.object(CLI.nzfetch, "fetch_json", **fetch_kw),
            mock.patch.object(sys, "argv", ["cli.py", *argv]),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            try:
                CLI.main()
                code = 0
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
        return code, stdout.getvalue(), stderr.getvalue()

    def test_search_handles_null_and_valid_ckan_fields(self):
        code, stdout, stderr = self.invoke_cli(["search", "water"], payload=SAMPLES["search_with_nulls"])
        self.assertEqual(code, 0, stderr)
        self.assertIn("Dataset With Null Fields (null-fields-dataset)", stdout)
        self.assertIn("Water Quality NZ (water-quality-nz)", stdout)
        self.assertIn("modified: 2026-07-19", stdout)
        self.assertIn("org: Stats NZ | resources: 1", stdout)

        code, stdout, stderr = self.invoke_cli(["search", "water", "--json"], payload=SAMPLES["search_with_nulls"])
        self.assertEqual(code, 0, stderr)
        data = json.loads(stdout)
        self.assertEqual(data["count"], 2)
        self.assertIsNone(data["datasets"][0]["notes"])
        self.assertIsNone(data["datasets"][0]["metadata_modified"])
        self.assertEqual(data["datasets"][0]["resource_count"], 0)
        self.assertEqual(data["datasets"][1]["notes"], "")
        self.assertEqual(data["datasets"][1]["organization"], "Stats NZ")

    def test_dataset_handles_null_notes_and_null_resources(self):
        code, stdout, stderr = self.invoke_cli(["dataset", "null-fields-dataset"], payload=SAMPLES["dataset_with_nulls"])
        self.assertEqual(code, 0, stderr)
        self.assertIn("Dataset With Null Fields (null-fields-dataset)", stdout)
        self.assertIn("resources: 0", stdout)

        code, stdout, stderr = self.invoke_cli(
            ["dataset", "null-fields-dataset", "--json"], payload=SAMPLES["dataset_with_nulls"]
        )
        self.assertEqual(code, 0, stderr)
        data = json.loads(stdout)
        self.assertIsNone(data["dataset"]["notes"])
        self.assertEqual(data["dataset"]["resources"], [])

        # Empty string notes vs null notes with non-empty resources
        with_empty = copy.deepcopy(SAMPLES["dataset_twelve_resources"])
        with_empty["result"]["notes"] = ""
        code, stdout, stderr = self.invoke_cli(["dataset", "twelve-resource-dataset"], payload=with_empty)
        self.assertEqual(code, 0, stderr)
        self.assertIn("Twelve Resource Dataset (twelve-resource-dataset)", stdout)

        with_null_notes = copy.deepcopy(SAMPLES["dataset_twelve_resources"])
        with_null_notes["result"]["notes"] = None
        code, stdout, stderr = self.invoke_cli(["dataset", "twelve-resource-dataset"], payload=with_null_notes)
        self.assertEqual(code, 0, stderr)
        self.assertIn("Resource 1 [CSV]", stdout)

    def test_non_positive_limit_rejected_with_exit_2(self):
        for argv in (
            ["orgs", "--limit", "-1", "--json"],
            ["orgs", "--limit", "0", "--json"],
            ["search", "water", "--limit", "-1", "--json"],
            ["search", "water", "--limit", "0", "--json"],
            ["resource", "res-1", "--limit", "-1", "--json"],
            ["resource", "res-1", "--limit", "0", "--json"],
        ):
            with self.subTest(argv=argv):
                code, _stdout, stderr = self.invoke_cli(
                    argv, side_effect=AssertionError("network must not be called for invalid --limit")
                )
                self.assertEqual(code, 2, stderr)
                self.assertIn("usage:", stderr.lower())

    def test_positive_limits_work_for_orgs(self):
        code, stdout, stderr = self.invoke_cli(["orgs", "--limit", "2", "--json"], payload=SAMPLES["orgs_three"])
        self.assertEqual(code, 0, stderr)
        data = json.loads(stdout)
        self.assertEqual([o["name"] for o in data["organisations"]], ["stats-nz", "mbie"])

    def test_human_mode_does_not_silently_truncate_records_or_resources(self):
        code, stdout, stderr = self.invoke_cli(
            ["resource", "res-1", "--limit", "7"], payload=SAMPLES["resource_seven_records"]
        )
        self.assertEqual(code, 0, stderr)
        self.assertIn("7 shown", stdout)
        record_lines = [line for line in stdout.splitlines() if line.startswith("- ")]
        self.assertEqual(len(record_lines), 7, stdout)
        self.assertIn('"n": 7', stdout)

        code, stdout, stderr = self.invoke_cli(
            ["dataset", "twelve-resource-dataset"], payload=SAMPLES["dataset_twelve_resources"]
        )
        self.assertEqual(code, 0, stderr)
        self.assertIn("resources: 12", stdout)
        resource_lines = [line for line in stdout.splitlines() if line.startswith("- ")]
        self.assertEqual(len(resource_lines), 12, stdout)
        self.assertIn("Resource 12 [CSV]", stdout)

    def test_long_notes_and_long_records_show_explicit_truncation_marker(self):
        long_ds = copy.deepcopy(SAMPLES["dataset_twelve_resources"])
        long_ds["result"]["notes"] = "A" * 600
        code, stdout, stderr = self.invoke_cli(["dataset", "twelve-resource-dataset"], payload=long_ds)
        self.assertEqual(code, 0, stderr)
        self.assertIn("truncated", stdout.lower())

        long_res = copy.deepcopy(SAMPLES["resource_seven_records"])
        long_res["result"]["records"] = [{"blob": "B" * 400}]
        code, stdout, stderr = self.invoke_cli(["resource", "res-1", "--limit", "1"], payload=long_res)
        self.assertEqual(code, 0, stderr)
        self.assertIn("truncated", stdout.lower())

    def test_malformed_ckan_payloads_fail_closed_with_exit_6(self):
        bad_cases = [
            (["orgs", "--json"], ["not-a-dict"]),
            (["orgs", "--json"], {"success": "true", "result": []}),
            (["orgs", "--json"], {"success": True, "result": {"not": "a-list"}}),
            (["orgs", "--json"], {"success": True, "result": ["not-a-dict"]}),
            (["search", "water", "--json"], {"success": True, "result": "not-a-dict"}),
            (["search", "water", "--json"], {"success": True, "result": {"count": "many", "results": []}}),
            (["search", "water", "--json"], {"success": True, "result": {"count": 1, "results": "not-a-list"}}),
            (["search", "water", "--json"], {"success": True, "result": {"count": 1, "results": [123]}}),
            (["dataset", "d1", "--json"], {"success": True, "result": None}),
            (["dataset", "d1", "--json"], {"success": True, "result": {"id": "d1", "resources": "bad"}}),
            (["dataset", "d1", "--json"], {"success": True, "result": {"id": "d1", "resources": ["bad"]}}),
            (["resource", "r1", "--json"], {"success": True, "result": []}),
            (["resource", "r1", "--json"], {"success": True, "result": {"total": 1, "records": None}}),
            (["resource", "r1", "--json"], {"success": True, "result": {"total": 1, "records": ["bad"]}}),
        ]
        for argv, bad_payload in bad_cases:
            with self.subTest(argv=argv, bad_payload=bad_payload):
                code, _stdout, stderr = self.invoke_cli(argv, payload=bad_payload)
                self.assertEqual(code, 6, f"expected exit 6, got {code}; stderr={stderr!r}")
                self.assertNotIn("Traceback", stderr)

    def test_non_finite_numbers_rejected(self):
        for bad_val in (float("nan"), float("inf"), float("-inf")):
            payload = {
                "success": True,
                "result": {"total": 1, "fields": [], "records": [{"value": bad_val}]},
            }
            for argv in (["resource", "r1", "--json"], ["resource", "r1"]):
                with self.subTest(bad_val=bad_val, argv=argv):
                    code, stdout, stderr = self.invoke_cli(argv, payload=payload)
                    self.assertEqual(code, 6, f"expected exit 6, got {code}; stdout={stdout!r}; stderr={stderr!r}")
                    self.assertEqual(stdout, "")

    def test_typed_network_and_waf_exit_codes(self):
        cases = [
            (CLI.nzfetch.Blocked("blocked after 1 attempt(s) (bot-challenge interstitial)"), 4),
            (CLI.nzfetch.RateLimited("rate-limited", retry_after="30"), 4),
            (CLI.nzfetch.FetchError("unavailable after 1 attempt(s) (network error: timed out)"), 5),
            (CLI.nzfetch.FetchError("invalid JSON from https://catalogue.data.govt.nz/...: Expecting value"), 6),
        ]
        for exc, expected_code in cases:
            with self.subTest(exc=type(exc).__name__, expected_code=expected_code):
                code, _stdout, stderr = self.invoke_cli(["orgs", "--json"], side_effect=exc)
                self.assertEqual(code, expected_code, stderr)

    def test_smoke_test_skips_waf_and_outage_and_fails_on_schema_error(self):
        smoke = load_module("data_govt_nz_smoke_test_under_test", SMOKE_PATH)
        self.assertTrue(hasattr(smoke, "main"), "smoke_test.py must expose a callable main() for deterministic testing")

        def run_smoke_with_live_result(returncode: int, stderr: str) -> tuple[int, str]:
            def fake_run(cmd, **kw):
                if "--help" in cmd:
                    return subprocess.CompletedProcess(cmd, 0, stdout="usage: cli.py", stderr="")
                if "--limit" in cmd and ("-1" in cmd or "0" in cmd):
                    return subprocess.CompletedProcess(cmd, 2, stdout="", stderr="usage: cli.py: limit must be positive")
                return subprocess.CompletedProcess(cmd, returncode, stdout="", stderr=stderr)

            stdout = io.StringIO()
            with mock.patch.object(subprocess, "run", side_effect=fake_run), contextlib.redirect_stdout(stdout):
                code = smoke.main()
            return code, stdout.getvalue()

        # Exit 4 (Incapsula WAF block) must SKIP and exit 0
        code, out = run_smoke_with_live_result(
            4, "data-govt-nz: network error: https://catalogue.data.govt.nz/... blocked after 1 attempt(s) (bot-challenge interstitial)"
        )
        self.assertEqual(code, 0, out)
        self.assertIn("[SKIP] live", out)
        self.assertNotIn("[FAIL]", out)

        # Exit 5 (network outage) must SKIP and exit 0
        code, out = run_smoke_with_live_result(
            5, "data-govt-nz: network error: https://catalogue.data.govt.nz/... unavailable after 1 attempt(s) (network error: timed out)"
        )
        self.assertEqual(code, 0, out)
        self.assertIn("[SKIP] live", out)
        self.assertNotIn("[FAIL]", out)

        # Exit 6 (schema failure) must FAIL and exit 1
        code, out = run_smoke_with_live_result(6, "data-govt-nz: schema failure: invalid JSON")
        self.assertEqual(code, 1, out)
        self.assertIn("[FAIL] live", out)


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(DataGovtNzContractTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        return 1
    return run_contract_test(SKILL_DIR)


if __name__ == "__main__":
    raise SystemExit(main())
