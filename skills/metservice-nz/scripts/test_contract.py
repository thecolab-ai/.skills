#!/usr/bin/env python3
"""Deterministic repository and XML namespace contract test for metservice-nz."""
from __future__ import annotations

import importlib.util
import io
import json
import sys
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402


def run_warnings_namespace_tests() -> None:
    spec = importlib.util.spec_from_file_location("metservice_contract_cli", Path(__file__).with_name("cli.py"))
    assert spec and spec.loader
    cli = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)

    valid_atom = """<?xml version="1.0" encoding="utf-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <title>Current Watches, Warnings and Advisories</title>
      <updated>2026-12-14T20:12:30+13:00</updated>
      <entry>
        <title>Heavy Rain Warning</title>
        <id>urn:test:1</id>
      </entry>
    </feed>"""
    parsed = cli.parse_warnings_atom(valid_atom)
    assert len(parsed["entries"]) == 1 and parsed["entries"][0]["title"] == "Heavy Rain Warning"

    for bad_feed, label in (
        ('<feed xmlns="http://example.com/wrong-atom"><entry><title>Heavy Rain Warning</title></entry></feed>', "wrong Atom namespace"),
        ("<feed><entry><title>Heavy Rain Warning</title></entry></feed>", "missing Atom namespace"),
        ("<html><body>not an atom feed</body></html>", "HTML shell"),
    ):
        try:
            cli.parse_warnings_atom(bad_feed)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{label} returned empty warnings instead of failing closed")

    for bad_cap, label in (
        ('<alert xmlns="http://example.com/wrong-cap"><info><headline>Storm</headline></info></alert>', "wrong CAP namespace"),
        ("<alert><info><headline>Storm</headline></info></alert>", "missing CAP namespace"),
    ):
        try:
            cli.parse_cap_alert(bad_cap)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{label} returned empty detail instead of failing closed")

    with patch.object(
        cli,
        "fetch_xml",
        return_value='<feed xmlns="http://example.com/wrong-atom"><entry><title>Red Warning</title></entry></feed>',
    ):
        err_buf = io.StringIO()
        try:
            with redirect_stderr(err_buf):
                cli.scrape_warnings()
        except SystemExit as exc:
            assert exc.code == 6, f"expected exit 6 on wrong-namespace warnings feed, got {exc.code}"
        else:
            raise AssertionError("scrape_warnings exited cleanly with zero warnings on wrong XML namespace")


def main() -> int:
    result = audit_skill(SKILL_DIR)
    try:
        run_warnings_namespace_tests()
    except (AssertionError, Exception) as exc:
        result["ok"] = False
        result["errors"].append(f"parser contract failed: {type(exc).__name__}: {exc}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
