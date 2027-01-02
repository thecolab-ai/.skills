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


LIVE = [
    ("prior approval", ("approval",), lambda d: d["meta"]["total"] >= 5 and "$" in json.dumps(d["results"])),
    ("tiers", ("tier",), lambda d: len(d["results"]) >= 3),
    ("a word the pages do not use", ("find", "zebra"), lambda d: d["meta"]["total"] == 0),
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
