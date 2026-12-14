#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

SKILL_DIR = Path(__file__).resolve().parents[1]
CLI_MJS = SKILL_DIR / "scripts" / "cli.mjs"


def test_invalid_dates_rejected_before_network() -> None:
    for bad_date in ("2026-02-30", "2026-13-45", "2026-02-29"):
        cp = subprocess.run(
            ["node", str(CLI_MJS), "search", "AKL", "WLG", bad_date],
            text=True,
            capture_output=True,
            timeout=15,
        )
        assert cp.returncode != 0, f"invalid date {bad_date} was accepted"
        assert "Invalid calendar date" in cp.stderr, (
            f"expected clean calendar date error for {bad_date}, got: {cp.stderr!r}"
        )


def test_null_price_human_output_and_flatten_fail_closed() -> None:
    script = f"""
import {{ flatten, printHuman, parseIsoDate }} from {json.dumps(CLI_MJS.as_uri())};
parseIsoDate('2024-02-29');
const raw = [{{
  currencyCode: 'NZD',
  routes: {{
    aklwlg: {{
      flights: {{
        20260801: [
          {{ flightId: 'JQ1', departureTime: '2026-08-01T08:00:00', arrivalTime: '2026-08-01T09:00:00', price: null, soldOut: true, member: false, stopCount: 0, fareClasses: [] }},
          {{ flightId: 'JQ2', departureTime: '2026-08-01T10:00:00', arrivalTime: '2026-08-01T11:00:00', price: 79.99, soldOut: false, member: false, stopCount: 0, fareClasses: ['Starter'] }}
        ]
      }}
    }}
  }}
}}];
const res = flatten(raw, {{ origin: 'AKL', destination: 'WLG', date: '2026-08-01', days: 1 }});
printHuman(res, 10);
let threw = false;
try {{ flatten({{ notAnArray: true }}, {{ origin: 'AKL', destination: 'WLG', date: '2026-08-01', days: 1 }}); }} catch (e) {{ threw = true; }}
if (!threw) {{ console.error('flatten failed open on non-array'); process.exit(2); }}
"""
    cp = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        text=True,
        capture_output=True,
        timeout=15,
    )
    assert cp.returncode == 0, f"node test failed: {cp.stderr or cp.stdout}"
    assert "$null" not in cp.stdout, f"printed $null in human output:\n{cp.stdout}"
    assert "N/A SOLD OUT" in cp.stdout, f"expected N/A SOLD OUT in human output:\n{cp.stdout}"
    assert "NZD $79.99" in cp.stdout, f"expected NZD $79.99 in human output:\n{cp.stdout}"


def test_skill_md_mentions_node_compatibility() -> None:
    text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    compat_line = next((line for line in text.splitlines() if line.startswith("compatibility:")), "")
    assert "Node.js 18+" in compat_line, f"SKILL.md compatibility missing Node.js 18+: {compat_line!r}"


if __name__ == "__main__":
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        raise SystemExit(rc)
    test_invalid_dates_rejected_before_network()
    test_null_price_human_output_and_flatten_fail_closed()
    test_skill_md_mentions_node_compatibility()
    print("[PASS] contract jetstar-flights date validation, null price formatting, and compatibility")
    raise SystemExit(0)
