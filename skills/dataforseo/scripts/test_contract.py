#!/usr/bin/env python3
"""Deterministic repository contract and regression tests for dataforseo."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    cli_path = SKILL_DIR / "scripts" / "cli.py"
    spec = importlib.util.spec_from_file_location("dataforseo_cli_contract", cli_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


CLI = _load_cli()
FAKE_ENV = {"DATAFORSEO_LOGIN": "user@example.test", "DATAFORSEO_PASSWORD": "test-password"}


def _run_cli(argv: list[str], responses: list[object]):
    it = iter(responses)
    stdout, stderr = io.StringIO(), io.StringIO()
    with (
        patch.dict(os.environ, FAKE_ENV, clear=False),
        patch.object(CLI.DataForSEOClient, "_send", side_effect=lambda *a, **kw: next(it)),
        patch.object(CLI.time, "sleep", return_value=None),
        contextlib.redirect_stdout(stdout),
        contextlib.redirect_stderr(stderr),
    ):
        try:
            CLI.main(argv)
            return 0, stdout.getvalue(), stderr.getvalue()
        except SystemExit as exc:
            return exc.code, stdout.getvalue(), stderr.getvalue()


class _FakeHTTPResponse:
    def __init__(self, body: bytes, url: str = "https://api.dataforseo.com/v3/serp/google/organic/live/advanced"):
        self._body = body
        self._url = url

    def read(self) -> bytes:
        return self._body

    def geturl(self) -> str:
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class DataForSEORegressionTests(unittest.TestCase):
    def test_falsy_zero_and_valid_values_suggestions(self):
        resp = {
            "status_code": 20000,
            "tasks": [{
                "status_code": 20000,
                "result": [{
                    "items": [
                        {"keyword": "zero kw", "keyword_info": {"search_volume": 0, "cpc": 0.0}},
                        {"keyword": "normal kw", "keyword_info": {"search_volume": 1200, "cpc": 1.45}},
                        {"keyword": "nested zero", "keyword_data": {"keyword_info": {"search_volume": 0, "cpc": 0}}},
                        {"keyword": "missing kw", "keyword_info": {"search_volume": None, "cpc": None}},
                    ],
                }],
            }],
        }
        code, out, err = _run_cli(["suggestions", "garden"], [resp])
        self.assertEqual(code, 0, err)
        lines = {line.split()[0] + " " + line.split()[1]: line for line in out.splitlines() if "kw" in line or "zero" in line}
        self.assertRegex(lines["zero kw"], r"zero kw\s+0\s+0\.00")
        self.assertRegex(lines["normal kw"], r"normal kw\s+1200\s+1\.45")
        self.assertRegex(lines["nested zero"], r"nested zero\s+0\s+0\.00")
        self.assertRegex(lines["missing kw"], r"missing kw\s+-\s+-")

    def test_falsy_zero_and_valid_values_competitors(self):
        resp = {
            "status_code": 20000,
            "tasks": [{
                "status_code": 20000,
                "result": [{
                    "items": [
                        {
                            "domain": "zero.example",
                            "intersections": 0,
                            "full_domain_metrics": {"organic": {"count": 0, "etv": 0.0}},
                        },
                        {
                            "domain": "active.example",
                            "intersections": 42,
                            "full_domain_metrics": {"organic": {"count": 350, "etv": 1250.4}},
                        },
                    ],
                }],
            }],
        }
        code, out, err = _run_cli(["competitors", "site.example"], [resp])
        self.assertEqual(code, 0, err)
        zero_line = next(line for line in out.splitlines() if "zero.example" in line)
        active_line = next(line for line in out.splitlines() if "active.example" in line)
        self.assertRegex(zero_line, r"zero\.example\s+0\s+0\s+0\b")
        self.assertRegex(active_line, r"active\.example\s+42\s+350\s+1250\b")

    def test_falsy_zero_and_valid_values_volume(self):
        resp = {
            "status_code": 20000,
            "tasks": [{
                "status_code": 20000,
                "result": [
                    {"keyword": "zero comp", "search_volume": 0, "cpc": 0.0, "competition": 0},
                    {"keyword": "normal comp", "search_volume": 5400, "cpc": 2.35, "competition": "MEDIUM"},
                ],
            }],
        }
        code, out, err = _run_cli(["volume", "zero comp", "normal comp"], [resp])
        self.assertEqual(code, 0, err)
        zero_line = next(line for line in out.splitlines() if "zero comp" in line)
        normal_line = next(line for line in out.splitlines() if "normal comp" in line)
        self.assertRegex(zero_line, r"zero comp\s+0\s+0\.00\s+0\b")
        self.assertRegex(normal_line, r"normal comp\s+5400\s+2\.35\s+MEDIUM\b")

    def test_none_and_non_dict_envelopes_fail_closed_with_schema_exit_code(self):
        cases = [
            (["serp", "test"], [None]),
            (["serp", "test"], [[]]),
            (["serp", "test"], [{"status_code": 20000, "tasks": [None]}]),
            (["serp", "test"], [{"status_code": 20000, "tasks": "bad"}]),
            (["backlinks", "site.example"], [{"status_code": 20000, "tasks": [{"status_code": 20000, "result": [None]}]}]),
            (["volume", "test"], [{"status_code": 20000, "tasks": [{"status_code": 20000, "result": [None]}]}]),
            (["serp", "test"], [{"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": [None]}]}]}]),
            (["serp", "test"], [{"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": "bad"}]}]}]),
            (["suggestions", "test"], [{"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": [None]}]}]}]),
            (["competitors", "site.example"], [{"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": [None]}]}]}]),
            (["domain", "site.example"], [{"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": [{"metrics": "bad"}]}]}]}]),
            (["domain", "site.example"], [{"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": [{"metrics": {"organic": "bad"}}]}]}]}]),
            (["appsearch", "test", "--timeout", "10"], [{"status_code": 20000, "tasks": [None]}]),
            (["appsearch", "test", "--timeout", "10"], [
                {"status_code": 20000, "tasks": [{"status_code": 20100, "id": "tid-1"}]},
                {"status_code": 20000, "tasks": [None]},
            ]),
            (["appreviews", "123", "--timeout", "10"], [
                {"status_code": 20000, "tasks": [{"status_code": 20100, "id": "tid-2"}]},
                {"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": [None]}]}]},
            ]),
        ]
        for argv, responses in cases:
            with self.subTest(argv=argv, responses=responses):
                code, _out, err = _run_cli(argv, responses)
                self.assertEqual(code, 6, f"expected schema exit code 6, got {code} (stderr={err!r})")
                self.assertIn("unexpected response schema", err.lower())

    def test_domain_metrics_null_and_empty_valid_envelopes(self):
        # DataForSEO legitimately returns null for empty metrics/result/items.
        code, out, err = _run_cli(
            ["domain", "site.example"],
            [{"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": [{"metrics": None}]}]}]}],
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Organic keywords : -", out)

        code, out, err = _run_cli(
            ["serp", "empty query", "--json"],
            [{"status_code": 20000, "tasks": [{"status_code": 20000, "result": None}]}],
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"keyword": "empty query", "items": []})

        code, out, err = _run_cli(
            ["backlinks", "site.example"],
            [{"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"backlinks": 0, "rank": None}]}]}],
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Backlinks              : 0", out)
        self.assertIn("Domain rank            : -", out)

    def test_non_finite_numbers_rejected(self):
        # 1. Raw HTTP JSON with NaN/Infinity must fail closed with exit code 6.
        client = CLI.DataForSEOClient("user@example.test", "test-password")
        for bad_body in (b'{"status_code": 20000, "cpc": NaN}', b'{"status_code": 20000, "cpc": Infinity}'):
            stderr = io.StringIO()
            with (
                patch.object(client.opener, "open", return_value=_FakeHTTPResponse(bad_body)),
                contextlib.redirect_stderr(stderr),
            ):
                with self.assertRaises(SystemExit) as cm:
                    client._send("POST", "v3/serp/google/organic/live/advanced", [{"keyword": "x"}])
                self.assertEqual(cm.exception.code, 6)

        # 2. Mocked response dict with float("nan") must fail closed (never emit NaN JSON).
        code, out, err = _run_cli(
            ["volume", "nan kw", "--json"],
            [{"status_code": 20000, "tasks": [{"status_code": 20000, "result": [
                {"keyword": "nan kw", "search_volume": 10, "cpc": float("nan"), "competition": "LOW"},
            ]}]}],
        )
        self.assertEqual(code, 6, err)
        self.assertEqual(out, "")

        # 3. Non-finite review rating must fail closed instead of crashing in int(rv).
        code, _out, err = _run_cli(
            ["appreviews", "123", "--timeout", "10"],
            [
                {"status_code": 20000, "tasks": [{"status_code": 20100, "id": "tid-nan"}]},
                {"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": [
                    {"title": "bad", "rating": {"value": float("nan")}},
                ]}]}]},
            ],
        )
        self.assertEqual(code, 6, err)

        # 4. emit(..., allow_nan=False) fails closed with exit code 6 on non-finite payloads.
        stderr = io.StringIO()
        ns = type("Args", (), {"json": True})()
        with contextlib.redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as cm:
                CLI.emit(ns, [], {"value": float("inf")})
            self.assertEqual(cm.exception.code, 6)

    def test_appsearch_and_appreviews_zero_values(self):
        code, out, err = _run_cli(
            ["appsearch", "test", "--timeout", "10"],
            [
                {"status_code": 20000, "tasks": [{"status_code": 20100, "id": "tid-as"}]},
                {"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": [
                    {"rank_absolute": 1, "title": "Zero App", "app_id": "111", "rating": {"value": 0.0, "votes_count": 0}},
                    {"rank_absolute": 2, "title": "No Votes", "app_id": "222", "rating": {}, "reviews_count": None},
                ]}]}]},
            ],
        )
        self.assertEqual(code, 0, err)
        self.assertRegex(out, r"Zero App\s+0\.0\s+0\s+111")
        self.assertRegex(out, r"No Votes\s+-\s+-\s+222")

        code, out, err = _run_cli(
            ["appreviews", "111", "--worst", "--timeout", "10"],
            [
                {"status_code": 20000, "tasks": [{"status_code": 20100, "id": "tid-ar"}]},
                {"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": [
                    {"title": "Five", "rating": {"value": 5}},
                    {"title": "Zero", "rating": {"value": 0}},
                    {"title": "Missing", "rating": None},
                ]}]}]},
            ],
        )
        self.assertEqual(code, 0, err)
        self.assertLess(out.index("Zero"), out.index("Five"))
        self.assertLess(out.index("Five"), out.index("Missing"))
        self.assertIn("☆☆☆☆☆  Zero", out)

    def test_validate_valid_end_to_end_with_zeros_and_values(self):
        responses = [
            # keyword_ideas
            {"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": [
                {"keyword": "tree app", "keyword_info": {"search_volume": 0, "cpc": 0.0}, "search_intent_info": {"main_intent": "commercial"}},
                {"keyword": "orchard care", "keyword_info": {"search_volume": 1500, "cpc": 1.2}, "search_intent_info": {"main_intent": "informational"}},
            ]}]}]},
            # related_keywords
            {"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": [
                {"keyword_data": {"keyword": "fruit tree pruning", "keyword_info": {"search_volume": 320, "cpc": 0.8}}},
            ]}]}]},
            # search_intent
            {"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": [
                {"keyword": "fruit tree app", "keyword_intent": {"label": "commercial", "probability": 0.9}},
            ]}]}]},
            # search_volume
            {"status_code": 20000, "tasks": [{"status_code": 20000, "result": [
                {"keyword": "fruit tree app", "search_volume": 0, "cpc": 0.0},
            ]}]},
            # serp
            {"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": [
                {"type": "organic", "domain": "apps.apple.com", "rank_absolute": 1, "title": "Tree App"},
            ]}]}]},
            # app_searches task_post + task_get
            {"status_code": 20000, "tasks": [{"status_code": 20100, "id": "tid-val"}]},
            {"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": [
                {"rank_absolute": 1, "title": "Tree App", "app_id": "12345", "rating": {"value": 4.5, "votes_count": 0}},
            ]}]}]},
        ]
        code, out, err = _run_cli(["validate", "fruit tree app", "--json", "--timeout", "10"], responses)
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(payload["signals"]["seed_volume"], 0)
        self.assertEqual(payload["signals"]["max_app_ratings"], 0)
        self.assertEqual(payload["scores"]["demand"], "negligible")

    def test_docs_match_async_and_authenticated_locations(self):
        skill_md = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        endpoints_md = (SKILL_DIR / "references" / "endpoints.md").read_text(encoding="utf-8")
        self.assertNotIn("this skill only calls synchronous `live` endpoints", skill_md)
        self.assertNotIn("All commands hit **v3 `live`**", endpoints_md)
        self.assertNotIn("unauthed\nGET", endpoints_md)
        self.assertNotIn("unauthed GET", endpoints_md)
        self.assertIn("401", endpoints_md)


def main() -> int:
    contract_rc = run_contract_test(SKILL_DIR)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(DataForSEORegressionTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if (contract_rc == 0 and result.wasSuccessful()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
