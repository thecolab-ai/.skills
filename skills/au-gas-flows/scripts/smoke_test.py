#!/usr/bin/env python3
"""One daily pipeline flow report."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture pipeline flow report and errors")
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
    assert rows and len(rows) == data["meta"]["total"]
    assert all(r["quality"] == "OK" or r["tj"] is None for r in rows)
    assert {r["direction"] for r in rows} == {"RECEIPT", "DELIVERY"}
    print("[PASS] live pipeline flow report", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
