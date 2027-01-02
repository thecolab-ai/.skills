#!/usr/bin/env python3
"""Check the fixtures offline, then ask the live source a few small questions."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json

import cli
import test_contract


def ask(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        cli.main([*args, "--json"])
    return json.loads(out.getvalue())


AREA = ("--near=-36.835,175.712", "--radius-km", "1")
LIVE = [
    ("moorings at Whitianga", ("permits", *AREA, "--purpose", "mooring", "--limit", "5"),
     lambda d: d["results"] and all(r["purpose"] == "Coastal - mooring" for r in d["results"])),
    ("applications", ("applications", *AREA, "--limit", "5"), lambda d: d["meta"]["newest_lodgement_in_region"]),
    ("nothing inland", ("permits", "--bbox", "175.6,-37.6,175.61,-37.59"), lambda d: d["meta"]["total"] == 0),
]


def main():
    test_contract.checks()
    print("[PASS] fixtures")
    for name, args, good in LIVE:
        data = ask(*args)
        error = data.get("error")
        if error and error["code"] in (4, 5):
            print(f"[SKIP] {name}: {error['message']}")
        elif error or not good(data):
            print(f"[FAIL] {name}: {error['message'] if error else 'unexpected answer ' + json.dumps(data)[:400]}")
            return 1
        else:
            print(f"[PASS] {name}: {len(data['results'])} records, data date {data['meta'].get('latest_data')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
