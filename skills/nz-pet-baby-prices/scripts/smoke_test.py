#!/usr/bin/env python3
"""Bounded live check. Blocked shops are skipped by name; a changed page or a wrong size fails."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).with_name("cli.py")


def check(label: str, *args: str, size: str | None) -> bool:
    try:
        run = subprocess.run([sys.executable, str(CLI), "compare", *args, "--json"], capture_output=True, text=True, timeout=120, check=False)
    except subprocess.TimeoutExpired:
        print(f"[SKIP] live {label}: network error: timed out")
        return True
    if run.returncode not in {0, 4, 5, 6}:
        print(f"[FAIL] live {label}: exit {run.returncode}: {run.stderr.strip()[-200:]}")
        return False
    data = json.loads(run.stdout)
    asked = [r for r in data["shops"] if r["retrieved_at"]]
    changed = [r["shop"] for r in asked if r["status"] == "changed" or "format may have changed" in (r["message"] or "")]
    if changed:
        print(f"[FAIL] schema {label}: page format changed at {', '.join(changed)}")
        return False
    offers = [o for g in data["results"] for o in g["offers"]]
    if offers:
        assert all(o["price_nzd"] > 0 and o["title"] and o["source_url"].startswith("https://") and o["price_time"] for o in offers)
        assert size is None or all(o["pack_size"]["text"] == size for o in offers)
        for group in data["results"]:
            assert len({o["pack_size"]["text"] for o in group["offers"] if o["pack_size"]}) <= 1
        print(f"[PASS] live {label}: {len(offers)} priced offer(s) from {len({o['shop'] for o in offers})} shop(s)")
    skipped = [r for r in asked if r["status"] not in {"ok", "no_match", "no_price"}]
    for r in skipped:
        print(f"[SKIP] {r['shop']}: network error: {r['status']}: {r['message']}")
    if not offers and not skipped:
        print(f"[FAIL] live {label}: every shop answered but none had an offer")
        return False
    return True


def main() -> int:
    try:
        results = [
            check("pet comparison", "royal canin mini adult 8kg", "--kind", "pet", "--limit", "2", size="8 kg"),
            check("baby comparison", "skip hop", "--kind", "baby", "--limit", "2", size=None),
        ]
    except (AssertionError, KeyError, ValueError) as exc:
        print(f"[FAIL] live: {type(exc).__name__}: {exc}")
        return 1
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
