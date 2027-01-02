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
    ("hearing aid subsidy", ("amounts", "hearing-aids"), lambda d: d["results"][0]["amounts"][0]["gst"] == "including"),
    ("income test", ("read", "income-test"), lambda d: d["meta"]["total"] >= 5),
    ("a word the page does not use", ("read", "childrens-glasses", "zebra"), lambda d: d["meta"]["total"] == 0),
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
