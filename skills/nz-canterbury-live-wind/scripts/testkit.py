#!/usr/bin/env python3
"""Offline stand-in for an ArcGIS server, and the shared test runner."""
import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import arcgis
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def fixture(name="source-sample.json"):
    return json.loads((ROOT / "tests" / "fixtures" / name).read_text(encoding="utf-8"))


class FakeServer:
    """Serves {layer path: {"layer": metadata, "features": [...]}} one page at a time, as ArcGIS does."""

    def __init__(self, layers, page=None, count=None, fail=None, keep=None):
        self.layers, self.page, self.count, self.fail, self.keep = layers, page, count, fail, keep
        self.asked = []

    def __call__(self, url, **_):
        parts = urlsplit(url)
        query = {k: v[0] for k, v in parse_qs(parts.query).items()}
        self.asked.append((parts.path, query))
        if self.fail is not None:
            raise self.fail
        path = parts.path.removesuffix("/query")
        entry = next(v for k, v in self.layers.items() if path.endswith(k))
        if not parts.path.endswith("/query"):
            return entry["layer"]
        rows = [r for r in entry["features"] if self.keep is None or self.keep(r, query)]
        if query.get("returnCountOnly"):
            return {"count": len(rows) if self.count is None else self.count}
        if query["f"] == "geojson":
            wanted = query["objectIds"].split(",")
            return {"type": "FeatureCollection",
                    "features": [s for s in entry.get("shapes", []) if str(s["id"]) in wanted]}
        start = int(query.get("resultOffset", 0))
        size = min(int(query["resultRecordCount"]), self.page or 1000)
        found = rows[start:start + size]
        return {"features": found, "exceededTransferLimit": start + len(found) < len(rows)}


class SkillCase(unittest.TestCase):
    maxDiff = None

    def ask(self, main, server, *argv, code=0):
        """Run the CLI against the stand-in and return its JSON."""
        out = io.StringIO()
        with patch.object(arcgis.nzfetch, "fetch_json", side_effect=server), contextlib.redirect_stdout(out):
            got = main([*argv, "--json"])
        self.assertEqual(got, code, out.getvalue())
        data = json.loads(out.getvalue())
        self.assertTrue(data["meta"]["source_url"].startswith("https://"))
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        self.assertNotIn("status", data)
        if code:
            self.assertEqual((data["error"]["code"], data["results"]), (code, []))
        return data

    def plain(self, main, server, *argv, code=0):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(arcgis.nzfetch, "fetch_json", side_effect=server), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(main(list(argv)), code, out.getvalue() + err.getvalue())
        return out.getvalue() + err.getvalue()

    def outages(self, main, *argv):
        """Blocked, limited, down and rejected requests are errors, never empty answers."""
        fetch = arcgis.nzfetch
        with patch.object(fetch, "fetch_json", return_value={"success": False, "count": 0}):
            with self.assertRaises(arcgis.SkillError) as failure:
                arcgis.count("layer")
            self.assertEqual(failure.exception.code, 6)
        self.ask(main, FakeServer({}, fail=fetch.Blocked("wall")), *argv, code=4)
        limited = self.ask(main, FakeServer({}, fail=fetch.RateLimited("429", retry_after="12")), *argv, code=4)
        self.assertEqual(limited["error"]["retry_after"], "12")
        self.ask(main, FakeServer({}, fail=fetch.FetchError("timed out")), *argv, code=5)
        self.ask(main, FakeServer({}, fail=fetch.UnexpectedReply("HTTP 404")), *argv, code=6)
        self.ask(main, lambda url, **_: {"error": {"code": 400, "message": "bad field"}}, *argv, code=6)
        self.ask(main, lambda url, **_: {"error": {"code": 503, "message": "busy"}}, *argv, code=5)
        self.ask(main, lambda url, **_: {"error": {"code": 499, "message": "token"}}, *argv, code=4)
        self.ask(main, lambda url, **_: ["not an object"], *argv, code=6)


def passed(module):
    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output).run(suite)
    if not result.wasSuccessful():
        print(output.getvalue(), file=sys.stderr)
    return result.wasSuccessful() and result.testsRun > 0


def contract(module):
    report = audit_skill(ROOT)
    if not passed(module):
        report["ok"] = False
        report["errors"].append("fixture tests failed")
    report["checks"].append("fixture_tests")
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


def smoke(module, main, probes):
    """Fixture tests, then each live probe: (label, arguments, check of the JSON answer)."""
    if not passed(module):
        print("[FAIL] fixture tests")
        return 1
    print("[PASS] fixture tests")
    failed = False
    for label, argv, check in probes:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main([*argv, "--json"])
        data = json.loads(out.getvalue())
        if code in (4, 5):
            print(f"[SKIP] live {label}: {data['error']['message']}")
        elif code or not check(data):
            print(f"[FAIL] live {label}: {data.get('error') or 'answer did not hold what was expected'}")
            failed = True
        else:
            print(f"[PASS] live {label}")
    return 1 if failed else 0
