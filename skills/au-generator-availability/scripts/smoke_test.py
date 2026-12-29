#!/usr/bin/env python3
"""One MT PASA report."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture MT PASA report and errors")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data
    rows = data["results"]
    assert len(rows) == data["meta"]["returned"] and data["meta"]["paging_complete"]
    assert len({r["duid"] for r in rows}) == len(rows)
    assert all(r["region"] in cli.REGIONS for r in rows)
    print("[PASS] live MT PASA offers", len(rows), data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
