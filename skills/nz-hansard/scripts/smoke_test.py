#!/usr/bin/env python3
"""Offline fixture check plus a bounded live probe of the Hansard feed."""
import json
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
from hansard_transcript import oral_question_excerpt, parse_transcript  # noqa: E402

daily = {"sitting_date": "2026-09-23", "title": "Wednesday, 23 September 2026", "volume": "797", "parliament": 54, "transcript_status": "corrected"}
record = parse_transcript((SKILL / "tests/fixtures/transcript-2026.html").read_text(encoding="utf-8"), daily, "2026-12-22T00:00:00Z")
questions = oral_question_excerpt(record)
assert questions[0]["title"] == "Finance" and questions[0]["turns"][0]["addressed_to"] == "Minister of Finance"
print("[PASS] fixture Hansard feed transcript, speaker turns and oral questions")

for argv, check in (
    (["latest", "--limit", "2"], lambda p: len(p["data"]) == 2 and p["total"] > 1800),
    (["search", "housing", "--from", "2010-01-01", "--to", "2010-12-31", "--limit", "2"], lambda p: p["data"] and all(r["sitting_date"].startswith("2010") for r in p["data"])),
    (["oral-questions", "--date", "2026-09-23", "--limit", "1"], lambda p: p["data"][0]["turns"] and p["data"][0]["text"]),
):
    run = subprocess.run([sys.executable, str(SKILL / "scripts/cli.py"), *argv, "--json"], capture_output=True, text=True, timeout=120)
    if run.returncode == 0:
        assert check(json.loads(run.stdout)), run.stdout[:500]
        print(f"[PASS] live Hansard {argv[0]}")
    elif run.returncode in {4, 5}:
        print(f"[SKIP] Hansard blocked/unavailable: {run.stderr.strip()[:200]}")
    else:
        print(run.stderr, file=sys.stderr)
        raise SystemExit(1)
