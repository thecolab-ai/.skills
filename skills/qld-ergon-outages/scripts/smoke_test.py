#!/usr/bin/env python3
"""Check timing labels offline and query the public register once."""
import io
import json
from contextlib import redirect_stdout

import cli
from fixture_checks import check_fixtures


def main():
    check_fixtures()
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    p = json.loads(out.getvalue())
    if code in (4, 5) or (code == 6 and "empty register" in p["error"]["message"]):
        print("[SKIP] live", p["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", p["error"]["message"])
        return 1
    assert p["results"] and p["meta"]["latest_data"]
    assert all(r["event_id"] and r["locations"] and r["timing_label"] for r in p["results"])
    print("[PASS] live register", p["meta"]["listed_events"], "events", p["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
