#!/usr/bin/env python3
"""Fixture checks, then a few bounded live questions."""
from __future__ import annotations

import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures

# (arguments, check of the JSON answer)
LIVE = [
    (["projects", "--airport", "wellington", "--year", "2025", "--project", "southern seawall"],
     lambda d: round(d["results"][0]["actual_year"], 1) == 5323.5),
    (["disclosures"], lambda d: len(d["results"]) == 3 and d["meta"]["latest_data"] >= "2025-06-30"),
]


def main() -> int:
    fixtures()
    print("[PASS] fixture checks")
    failed = False
    for argv, check in LIVE:
        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main([*argv, "--json"])
        data = json.loads(out.getvalue())
        name = " ".join(argv)
        if code in (4, 5):
            print(f"[SKIP] live {name}: {data['error']['message']}")
        elif code or not check(data):
            failed = True
            print(f"[FAIL] live {name}: {data.get('error', {}).get('message', 'unexpected answer')}")
        else:
            print(f"[PASS] live {name}: {len(data['results'])} results")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
