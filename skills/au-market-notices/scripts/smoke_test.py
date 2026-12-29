#!/usr/bin/env python3
"""One page of NEM notices."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture market notice report and errors")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data
    if not data["results"] and "error" not in data:
        assert data["meta"]["total"] == 0 and "listed" in data["meta"]["warning"]
        print("[PASS] live empty listing, coverage unknown")
        return 0
    rows = data["results"]
    assert len(rows) == 2 and data["meta"]["total"] >= 2
    assert rows[0]["notice_id"] == data["meta"]["first_listed_id"]
    assert all(r["reason"] and r["issue_date"] and r["reference"] for r in rows)
    print("[PASS] live market notices", [r["notice_id"] for r in rows])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
