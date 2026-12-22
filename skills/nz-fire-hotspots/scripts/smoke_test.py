#!/usr/bin/env python3
"""Fixture checks and independent bounded live probes for both default FIRMS feeds."""
from __future__ import annotations

import io
import json
import re
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from cli import DEFAULT_SATELLITES

CLI = Path(__file__).with_name("cli.py")
PROBE_TIMEOUT = 80
RESULT_LIMIT = 3
DEAD_LINK = re.compile(r"\bHTTP(?:\s+error)?\s*(?:404|410)\b", re.IGNORECASE)


def main() -> int:
    from test_contract import FireHotspots

    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(FireHotspots))
    if not outcome.wasSuccessful():
        print("[FAIL] fixture FIRMS parsing")
        return 1
    print("[PASS] fixture FIRMS parsing")
    return probe_live()


def probe_live() -> int:
    # Keep both subprocess budgets within the smoke runner's 90-second CI cap.
    statuses = set()
    with ThreadPoolExecutor(max_workers=len(DEFAULT_SATELLITES)) as pool:
        probes = [pool.submit(probe_satellite, satellite) for satellite in DEFAULT_SATELLITES]
        for probe in as_completed(probes):
            status, detail = probe.result()
            statuses.add(status)
            if status != "PASS":
                print(f"[{status}] live FIRMS files: {detail}", flush=True)
    if statuses == {"PASS"}:
        print("[PASS] live FIRMS files")
    return int("FAIL" in statuses)


def probe_satellite(satellite: str) -> tuple[str, str]:
    try:
        done = subprocess.run(
            [sys.executable, str(CLI), "detections", "--satellite", satellite, "--limit", str(RESULT_LIMIT), "--json"],
            capture_output=True, text=True, timeout=PROBE_TIMEOUT, check=False,
        )
    except subprocess.TimeoutExpired:
        return "SKIP", f"{satellite}: network timeout after {PROBE_TIMEOUT} seconds"
    try:
        payload = json.loads(done.stdout)
        meta = payload["meta"]
        failures = meta.get("satellites_not_checked", [])
        for failure in failures:
            feed, code, error = failure["satellite"], failure["code"], failure["error"]
            if code == 6:
                return "FAIL", f"schema_failure on {feed}: {error}"
            # An empty or frozen file is a dead feed that did answer, so only a network error is a skip.
            if code not in (4, 5) or DEAD_LINK.search(error) or "network error" not in error:
                return "FAIL", f"{feed}: {error}"
        if done.returncode:
            error = payload["error"]["message"]
            status = "SKIP" if done.returncode in (4, 5) and not DEAD_LINK.search(error) else "FAIL"
            return status, f"{satellite}: {error} (exit code {done.returncode})"
        if failures:
            failure = failures[0]
            return "SKIP", f"{failure['satellite']}: {failure['error']} (exit code {failure['code']})"
        checked = meta["satellites_checked"]
        assert len(checked) == 1 and checked[0]["satellite"] == satellite and checked[0]["rows_in_file"] > 0, "missing feed rows"
        assert len(payload["results"]) == min(RESULT_LIMIT, meta["detections_total"]), "unexpected result count"
    except (AssertionError, KeyError, TypeError, ValueError) as exc:
        return "FAIL", f"{satellite}: invalid CLI result: {exc}"
    return "PASS", satellite


if __name__ == "__main__":
    raise SystemExit(main())
