#!/usr/bin/env python3
"""Fixture tests plus bounded live probes for nz-camping-dog-rules."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import test_offline

CLI = Path(__file__).with_name("cli.py")
PROBES = (
    (["camping", "--lat", "-43.628", "--lon", "172.727"], lambda r: r[0]["council"] == "Christchurch City" and len(r) == 2),
    (["dogs", "--lat", "-41.29", "--lon", "174.78"], lambda r: r[0]["status"] == "no_map_found"),
)


def main() -> int:
    print(f"[PASS] fixture {test_offline.run()} offline tests")
    failed = False
    for args, check in PROBES:
        done = subprocess.run([sys.executable, str(CLI), *args, "--json"], text=True, capture_output=True, timeout=90, check=False)
        label = " ".join(args)
        try:
            body = json.loads(done.stdout)
        except json.JSONDecodeError:
            print(f"[FAIL] live {label}: no JSON")
            failed = True
            continue
        if done.returncode in (4, 5):
            print(f"[SKIP] live {label}: {body['error']['message']}")
        elif done.returncode or not body["results"] or not check(body["results"]):
            print(f"[FAIL] live {label}: exit {done.returncode} {json.dumps(body, ensure_ascii=False)[:300]}")
            failed = True
        elif errors := [r["error"] for r in body["results"] if r.get("error")]:
            # One map of several failed: a changed map is a failure, an outage is a skip.
            changed = [e for e in errors if e["code"] not in (4, 5)]
            print(f"[{'FAIL' if changed else 'SKIP'}] live {label}: {(changed or errors)[0]['message']}")
            failed = failed or bool(changed)
        else:
            print(f"[PASS] live {label}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
