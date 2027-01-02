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
    ("Bryce Street", ("area", "--near=-37.78675,175.2779", "--radius-m", "40"),
     lambda d: d["meta"]["routes_with_a_stop"] >= 1 and d["meta"]["total"] > d["meta"]["routes_with_a_stop"]),
    ("a stop", ("stop", "14001224"), lambda d: d["results"][0]["routes"]),
    ("an area with no buses", ("area", "--near=-37.0,175.9"), lambda d: d["meta"]["total"] == 0),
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
