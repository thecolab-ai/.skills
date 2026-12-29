"""Replay inert-markup and struck-price mutations on existing offline skill fixtures."""

import contextlib
import copy
import functools
import hashlib
import importlib
import io
import json
import re
import runpy
import socket
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "tests/fixtures/source_visibility_cases.json"
WRAPPERS = {
    "comment": ("<!--", "-->"),
    "hidden": ("<div hidden>", "</div>"),
    "script": ("<script>", "</script>"),
    "template": ("<template>", "</template>"),
    "strike-tag": ("<s>", "</s>"),
    "strike-inline": ('<span style="text-decoration:line-through">', "</span>"),
}


def signature(value):
    return re.sub(r"'retrieved_at': '[^']+'", "'retrieved_at': ''", repr(value))


def offline(*args, **kwargs):
    raise OSError("Source-visibility regressions must use offline fixtures")


def exercise(skill, cases):
    scripts = ROOT / "skills" / skill / "scripts"
    sys.path[:0] = [str(scripts), str(ROOT / "lib")]
    exercised = set()
    failures = []
    replaying = False

    def wrap(function):
        @functools.wraps(function)
        def replay(*args, **kwargs):
            nonlocal replaying
            previous = function(*args, **kwargs)
            if replaying:
                return previous
            for case in cases:
                name, kind, position, fingerprint, start, end, *rule = case
                key = name, kind
                if (name != function.__name__ or key in exercised or position >= len(args)
                        or not isinstance(args[position], str)):
                    continue
                source = args[position]
                if hashlib.sha256(source.encode()).hexdigest() != fingerprint:
                    continue
                exercised.add(key)
                if rule:
                    mutated = rule[0] + source
                else:
                    opening, closing = WRAPPERS[kind]
                    mutated = source[:start] + opening + source[start:end] + closing + source[end:]
                before, after, options = copy.deepcopy((args[:position], args[position + 1:], kwargs))
                replaying = True
                try:
                    observed = function(*before, mutated, *after, **options)
                    if signature(observed) == signature(previous):
                        failures.append(f"{name}: {kind} still substantiates the original result")
                except ValueError:
                    pass
                finally:
                    replaying = False
            return previous
        return replay

    output = io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output), \
            patch.object(socket.socket, "connect", offline):
        cli = importlib.import_module("cli")
        contract = importlib.import_module("contract_test")
        for name in {case[0] for case in cases}:
            setattr(cli, name, wrap(getattr(cli, name)))
        with patch.object(contract, "audit_skill", return_value={"ok": True, "checks": [], "errors": []}):
            try:
                runpy.run_path(str(scripts / "test_contract.py"), run_name="__main__")
            except SystemExit as exc:
                if exc.code:
                    raise
    missing = {(case[0], case[1]) for case in cases} - exercised
    if missing:
        failures.append(f"offline fixture did not exercise {sorted(missing)}")
    if failures:
        raise AssertionError("; ".join(failures))


class SourceVisibilityContractsTest(unittest.TestCase):
    def test_existing_fixtures_reject_nonrendered_evidence(self):
        cases = json.loads(CASES.read_text(encoding="utf-8"))

        def run(skill):
            return subprocess.run([sys.executable, __file__, "--fixture", skill], text=True,
                                  capture_output=True, timeout=30, cwd=ROOT, check=False)

        with ThreadPoolExecutor(max_workers=8) as executor:
            for skill, result in zip(cases, executor.map(run, cases), strict=True):
                with self.subTest(skill=skill):
                    self.assertEqual(result.returncode, 0, result.stderr[-2500:])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--fixture":
        selected = sys.argv[2]
        exercise(selected, json.loads(CASES.read_text(encoding="utf-8"))[selected])
    else:
        unittest.main()
