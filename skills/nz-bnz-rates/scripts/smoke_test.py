#!/usr/bin/env python3
"""Check all parsers offline and one live BNZ page."""
import contextlib
import io
import json

import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture tables, conditions, changed formats and errors")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(["investments", "--json"])
    data = json.loads(out.getvalue())
    if code:
        marker = "SKIP" if code in (4, 5) else "FAIL"
        print(f"[{marker}] {data['error']['message']}")
        return 0 if marker == "SKIP" else code
    assert data["meta"]["total_rows"] == 31
    assert all(t["conditions"] for t in data["results"])
    print("[PASS] live term deposit and Term PIE tables with conditions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
