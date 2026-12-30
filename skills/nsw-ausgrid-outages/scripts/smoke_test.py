#!/usr/bin/env python3
"""One Ausgrid outage map request."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture map events, times and missing estimates")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data.get("error")
    rows = data["results"]
    total = data["meta"]["type_total"]
    # The feed can carry bad rows; the CLI reports them as skipped.
    assert 0 < len(rows) <= total <= len(rows) + data["meta"]["skipped_count"]
    assert all(r["suburbs"] and r["reported_status"] for r in rows)
    print("[PASS] live Ausgrid unplanned listings", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
