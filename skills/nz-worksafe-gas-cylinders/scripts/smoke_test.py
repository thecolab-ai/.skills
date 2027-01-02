#!/usr/bin/env python3
"""Parser fixtures first, then one bounded live request set."""
from contextlib import redirect_stdout
import io
import json

import cli
from test_contract import LIVE, check_fixtures


def main() -> int:
    check_fixtures()
    print("[PASS] fixture parser checks")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*LIVE, "--json"])
    answer = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live check:", answer["error"]["message"])
        return 0
    if code or not answer["results"]:
        print("[FAIL] live check:", answer.get("error", {}).get("message", "no results"))
        return 1
    print("[PASS] live check:", answer["meta"]["matched"], "matched, partial:", answer["meta"]["partial"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
