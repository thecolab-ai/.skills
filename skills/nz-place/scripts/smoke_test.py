#!/usr/bin/env python3
"""Bounded live check. Upstream outages are skipped; wrong answers fail."""
import json
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]


def cli(*args):
    done = subprocess.run([sys.executable, str(SKILL_DIR / "scripts/cli.py"), *args, "--json"],
                          capture_output=True, text=True, timeout=150, check=False)
    return done.returncode, json.loads(done.stdout)


def main() -> int:
    fixture = json.loads((SKILL_DIR / "tests/fixtures/layers.json").read_text(encoding="utf-8"))
    assert fixture["addresses"] and fixture["areas"]
    print("[PASS] fixture layers present")
    failed = False
    checks = (
        ("address", ("address", "40 Gillies Avenue, Epsom", "--no-areas"),
         lambda d: d["match_status"] == "one_match" and abs(d["results"][0]["lat"] + 36.8716) < 0.01),
        ("ambiguous address", ("address", "2 Queen Street", "--no-areas"), lambda d: d["total_matches"] > 20),
        ("place", ("place", "Whakapapa Village", "--no-areas"), lambda d: d["match_status"] == "one_match"),
        ("point", ("point", "--lat", "-41.2907", "--lon", "174.7817"),
         lambda d: "Wellington City" in json.dumps(d, ensure_ascii=False) and d["results"][0]["areas_status"] in ("complete", "partial")),
    )
    for name, args, good in checks:
        code, data = cli(*args)
        if code in (4, 5):
            print(f"[SKIP] live {name}: {data['error']['message'][:160]}")
        elif code == 0 and (changed := [s for r in data["results"] for s in r.get("boundary_sets", []) if s.get("error_code") == 6]):
            failed = True
            print(f"[FAIL] schema {name}: {changed[0]['boundary_set']}: {changed[0]['error'][:160]}")
        elif code == 0 and good(data):
            print(f"[PASS] live {name}")
        else:
            failed = True
            print(f"[FAIL] live {name}: exit {code}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
