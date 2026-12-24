#!/usr/bin/env python3
"""One daily capacity report."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture capacity report and errors")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data
    rows = data["results"]
    assert len(rows) == data["meta"]["total"] and data["meta"]["paging_complete"]
    assert len({r["gas_day"] for r in rows}) == 7
    assert all(r["capacity_type"] in cli.TYPES for r in rows)
    print("[PASS] live capacity outlook", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
