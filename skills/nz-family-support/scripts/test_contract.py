#!/usr/bin/env python3
"""Deterministic contract tests for nz-family-support."""
from __future__ import annotations

import io
import json
import sys
import unittest
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SCRIPTS_DIR))

import cli  # noqa: E402
from contract_test import run_contract_test  # noqa: E402
import nzfetch  # noqa: E402


EXPECTED_ALLOWED_HOSTS = frozenset(
    {
        "check.msd.govt.nz",
        "www.ird.govt.nz",
        "www.workandincome.govt.nz",
    }
)


def run_cli_main(argv: list[str]) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        rc = cli.main(argv)
    return rc, stdout.getvalue(), stderr.getvalue()


class FamilySupportContractTests(unittest.TestCase):
    def setUp(self) -> None:
        urlopen_patch = patch.object(
            urllib.request,
            "urlopen",
            side_effect=AssertionError("unexpected raw urllib.request.urlopen call"),
        )
        opener_patch = patch.object(
            urllib.request.OpenerDirector,
            "open",
            side_effect=AssertionError("unexpected live OpenerDirector.open call"),
        )
        urlopen_patch.start()
        opener_patch.start()
        self.addCleanup(opener_patch.stop)
        self.addCleanup(urlopen_patch.stop)

    def test_verify_uses_nzfetch_with_allowed_hosts_on_head_success(self) -> None:
        url = "https://www.ird.govt.nz/support-for-families"
        calls: list[dict[str, object]] = []

        def fake_fetch_bytes(target_url: str, **kwargs: object) -> tuple[bytes, str, str]:
            calls.append({"url": target_url, **kwargs})
            return b"", "text/html", target_url

        with patch.object(nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes):
            result = cli.check_url(url, timeout=7)

        self.assertTrue(result["ok"])
        self.assertFalse(result["blocked"])
        self.assertEqual(result["method"], "HEAD")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["method"], "HEAD")
        self.assertEqual(calls[0]["timeout"], 7)
        self.assertEqual(calls[0]["expect_json"], False)
        self.assertEqual(frozenset(calls[0]["allowed_hosts"]), EXPECTED_ALLOWED_HOSTS)

    def test_verify_head_403_405_501_fall_back_to_get(self) -> None:
        url = "https://www.ird.govt.nz/support-for-families"
        cases = [
            (403, nzfetch.Blocked(f"{url} blocked after 1 attempt(s) (HTTP 403).")),
            (405, nzfetch.FetchError(f"HTTP 405 from {url}")),
            (501, nzfetch.FetchError(f"HTTP 501 from {url}")),
        ]
        for status, exc in cases:
            with self.subTest(status=status):
                methods: list[str] = []

                def fake_fetch_bytes(target_url: str, **kwargs: object) -> tuple[bytes, str, str]:
                    method = str(kwargs.get("method"))
                    methods.append(method)
                    self.assertEqual(frozenset(kwargs["allowed_hosts"]), EXPECTED_ALLOWED_HOSTS)
                    if method == "HEAD":
                        raise exc
                    return b"<html>ok</html>", "text/html", target_url

                with patch.object(nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes):
                    result = cli.check_url(url, timeout=5)

                self.assertEqual(methods, ["HEAD", "GET"])
                self.assertTrue(result["ok"])
                self.assertFalse(result["blocked"])
                self.assertEqual(result["method"], "GET")
                self.assertEqual(result["fallback_from"], f"HEAD HTTP {status}")

    def test_verify_head_empty_gzip_falls_back_to_get(self) -> None:
        url = "https://www.workandincome.govt.nz/products/a-z-benefits/childcare-subsidy.html"
        methods: list[str] = []

        def fake_fetch_bytes(target_url: str, **kwargs: object) -> tuple[bytes, str, str]:
            method = str(kwargs.get("method"))
            methods.append(method)
            if method == "HEAD":
                raise nzfetch.InvalidCompressedBody("invalid gzip response body")
            return b"<html>ok</html>", "text/html", target_url

        with patch.object(nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes):
            result = cli.check_url(url, timeout=5)

        self.assertEqual(methods, ["HEAD", "GET"])
        self.assertTrue(result["ok"])
        self.assertEqual(result["method"], "GET")

    def test_verify_waf_blocked_403_exits_4(self) -> None:
        url = "https://www.ird.govt.nz/support-for-families"
        methods: list[str] = []

        def fake_fetch_bytes(target_url: str, **kwargs: object) -> tuple[bytes, str, str]:
            methods.append(str(kwargs.get("method")))
            raise nzfetch.Blocked(f"{target_url} blocked after 1 attempt(s) (HTTP 403).")

        with patch.object(nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes):
            rc, stdout, _stderr = run_cli_main(["verify", "--limit", "1", "--json"])

        self.assertEqual(methods, ["HEAD", "GET"])
        self.assertEqual(rc, 4)
        payload = json.loads(stdout)
        self.assertFalse(payload["ok"])
        self.assertTrue(payload["blocked"])
        self.assertEqual(payload["results"][0]["error"], "blocked")
        self.assertTrue(payload["results"][0]["blocked"])
        self.assertEqual(payload["results"][0]["status"], 403)
        self.assertEqual(payload["results"][0]["url"], url)

    def test_verify_rate_limited_429_does_not_retry_get_and_exits_4(self) -> None:
        methods: list[str] = []

        def fake_fetch_bytes(target_url: str, **kwargs: object) -> tuple[bytes, str, str]:
            methods.append(str(kwargs.get("method")))
            raise nzfetch.RateLimited(f"{target_url} rate-limited after 1 attempt(s).", retry_after="45")

        with patch.object(nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes):
            rc, stdout, _stderr = run_cli_main(["verify", "--limit", "1", "--json"])

        self.assertEqual(methods, ["HEAD"])
        self.assertEqual(rc, 4)
        payload = json.loads(stdout)
        self.assertFalse(payload["ok"])
        self.assertTrue(payload["blocked"])
        self.assertEqual(payload["results"][0]["error"], "rate_limited")
        self.assertEqual(payload["results"][0]["status"], 429)
        self.assertEqual(payload["results"][0]["retry_after"], "45")

    def test_verify_upstream_unavailable_exits_5(self) -> None:
        for exc in (
            nzfetch.FetchError("HTTP 503 from https://www.ird.govt.nz/support-for-families"),
            nzfetch.FetchError("https://www.ird.govt.nz/support-for-families unavailable after 1 attempt(s) (network error: timed out)"),
        ):
            with self.subTest(exc=str(exc)):
                with patch.object(nzfetch, "fetch_bytes", side_effect=exc):
                    rc, stdout, _stderr = run_cli_main(["verify", "--limit", "1", "--json"])
                self.assertEqual(rc, 5)
                payload = json.loads(stdout)
                self.assertFalse(payload["ok"])
                self.assertFalse(payload["blocked"])
                self.assertEqual(payload["results"][0]["error"], "upstream_unavailable")

    def test_verify_mixed_blocked_and_upstream_exits_5(self) -> None:
        def fake_fetch_bytes(target_url: str, **kwargs: object) -> tuple[bytes, str, str]:
            if target_url.endswith("/support-for-families"):
                raise nzfetch.Blocked(f"{target_url} blocked after 1 attempt(s) (HTTP 406).")
            raise nzfetch.FetchError(f"HTTP 500 from {target_url}")

        with patch.object(nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes):
            rc, stdout, _stderr = run_cli_main(["verify", "--limit", "2", "--json"])

        self.assertEqual(rc, 5)
        payload = json.loads(stdout)
        self.assertFalse(payload["ok"])
        self.assertFalse(payload["blocked"])
        self.assertEqual(payload["results"][0]["error"], "blocked")
        self.assertEqual(payload["results"][1]["error"], "upstream_unavailable")

    def test_verify_disallowed_host_fails_closed_before_network(self) -> None:
        result = cli.check_url("https://unlisted.example/family-support", timeout=5)
        self.assertFalse(result["ok"])
        self.assertFalse(result["blocked"])
        self.assertEqual(result["error"], "upstream_unavailable")
        self.assertIn("allowlist", result["message"])

    def test_verify_rejects_non_positive_limit_and_timeout_before_network(self) -> None:
        bad_invocations = [
            ["verify", "--limit", "0", "--json"],
            ["verify", "--limit", "-1", "--json"],
            ["verify", "--all", "--limit", "0", "--json"],
            ["verify", "--timeout", "0", "--json"],
            ["verify", "--timeout", "-5", "--json"],
        ]
        for argv in bad_invocations:
            with self.subTest(argv=argv):
                with patch.object(nzfetch, "fetch_bytes", side_effect=AssertionError("network must not be called")):
                    rc, stdout, stderr = run_cli_main(argv)
                self.assertEqual(rc, 2)
                self.assertEqual(stdout, "")
                payload = json.loads(stderr)
                self.assertEqual(payload["error"], "invalid_input")
                self.assertEqual(payload["code"], 2)

    def test_search_rejects_non_positive_limit_and_accepts_valid_limit(self) -> None:
        for limit in ("0", "-1", "-10"):
            with self.subTest(limit=limit):
                rc, stdout, stderr = run_cli_main(["search", "childcare", "--limit", limit, "--json"])
                self.assertEqual(rc, 2)
                self.assertEqual(stdout, "")
                payload = json.loads(stderr)
                self.assertEqual(payload["error"], "invalid_input")
                self.assertEqual(payload["code"], 2)

        rc, stdout, stderr = run_cli_main(["search", "childcare", "--limit", "1", "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(stderr, "")
        payload = json.loads(stdout)
        self.assertEqual(payload["count"], 1)
        self.assertEqual(len(payload["results"]), 1)

    def test_invalid_source_exits_2_and_valid_source_exits_0(self) -> None:
        rc, stdout, stderr = run_cli_main(["show", "not-a-source", "--json"])
        self.assertEqual(rc, 2)
        self.assertEqual(stdout, "")
        payload = json.loads(stderr)
        self.assertEqual(payload["error"], "invalid_input")
        self.assertEqual(payload["code"], 2)
        self.assertIn("unknown source id", payload["message"])

        rc, stdout, stderr = run_cli_main(["show", "ird-familyboost", "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(stderr, "")
        payload = json.loads(stdout)
        self.assertEqual(payload["sources"][0]["id"], "ird-familyboost")

    def test_score_source_strips_punctuation_and_preserves_macrons(self) -> None:
        sources = cli.by_id()
        familyboost = sources["ird-familyboost"]
        support = sources["ird-support-for-families"]
        childcare_subsidy = sources["winz-childcare-subsidy"]
        wff = sources["ird-working-for-families"]

        self.assertEqual(cli.score_source(familyboost, "childcare,"), cli.score_source(familyboost, "childcare"))
        self.assertGreater(cli.score_source(familyboost, "childcare,"), 0)
        self.assertEqual(cli.score_source(support, "support."), cli.score_source(support, "support"))
        self.assertGreater(cli.score_source(support, "support."), 0)
        self.assertEqual(cli.score_source(familyboost, "reimbursement."), cli.score_source(familyboost, "reimbursement"))
        self.assertGreater(cli.score_source(familyboost, "reimbursement."), 0)
        self.assertEqual(cli.score_source(familyboost, "(daycare)!"), cli.score_source(familyboost, "daycare"))
        self.assertEqual(cli.score_source(familyboost, "kindy?"), cli.score_source(familyboost, "kindy"))
        self.assertEqual(cli.score_source(childcare_subsidy, "pre-school?"), cli.score_source(childcare_subsidy, "pre-school"))
        self.assertGreater(cli.score_source(wff, "wfftc"), 0)

        custom_source = {
            "id": "example-whanau-parenting",
            "title": "Whānau parenting support",
            "agency": "Official Agency",
            "category": "overview",
            "keywords": ["parenting", "whānau", "whānau-ora"],
            "use_for": ["supporting whānau parenting costs"],
        }
        self.assertEqual(cli.score_source(custom_source, "(parenting)"), cli.score_source(custom_source, "parenting"))
        self.assertGreater(cli.score_source(custom_source, "(parenting)"), 0)
        self.assertEqual(cli.score_source(custom_source, "whānau,"), cli.score_source(custom_source, "whānau"))
        self.assertGreater(cli.score_source(custom_source, "whānau,"), 0)
        self.assertEqual(cli.score_source(custom_source, "whānau-ora?"), cli.score_source(custom_source, "whānau-ora"))
        self.assertGreater(cli.score_source(custom_source, "whānau-ora?"), 0)

    def test_search_neighbouring_valid_queries_and_no_substring_false_positives(self) -> None:
        sources = cli.by_id()
        # "parenting" must not falsely match Accommodation Supplement via substring "rent".
        self.assertEqual(cli.score_source(sources["winz-accommodation-supplement"], "parenting"), 0)
        self.assertEqual(cli.score_source(sources["msd-accommodation-supplement-checker"], "parenting"), 0)

        rc, stdout, _stderr = run_cli_main(["search", "help with childcare fees", "--json"])
        self.assertEqual(rc, 0)
        ids = [item["id"] for item in json.loads(stdout)["results"]]
        self.assertEqual(ids[:2], ["ird-familyboost", "winz-childcare-subsidy"])

        rc, stdout, _stderr = run_cli_main(["search", "rent, accommodation supplement?", "--json"])
        self.assertEqual(rc, 0)
        ids = [item["id"] for item in json.loads(stdout)["results"]]
        self.assertEqual(ids[:2], ["msd-accommodation-supplement-checker", "winz-accommodation-supplement"])

        rc, stdout, _stderr = run_cli_main(["search", "working for families", "--json"])
        self.assertEqual(rc, 0)
        ids = set(item["id"] for item in json.loads(stdout)["results"])
        self.assertTrue({"ird-working-for-families", "ird-wff-msd-handoff", "winz-working-for-families"}.issubset(ids))


if __name__ == "__main__":
    outcome = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(FamilySupportContractTests)
    )
    if not outcome.wasSuccessful():
        raise SystemExit(1)
    raise SystemExit(run_contract_test(SKILL_DIR))
