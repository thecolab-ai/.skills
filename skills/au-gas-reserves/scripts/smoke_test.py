#!/usr/bin/env python3
"""One gas reserves report."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture reserves report and errors")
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
    assert len(rows) == data["meta"]["total"] and data["meta"]["paging_complete"]
    assert len({r["interest_id"] for r in rows}) == len(rows)
    assert all(tuple(r["developed_pj"]) == cli.LABELS for r in rows)
    print("[PASS] live field estimates", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
