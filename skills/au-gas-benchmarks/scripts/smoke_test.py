#!/usr/bin/env python3
"""One complete GSH benchmark report."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture dispatch reports and failure cases")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data
    assert data["meta"]["source_url"].endswith(".zip") and data["meta"]["complete"]
    assert {row["location"] for row in data["results"]} == set(cli.LOCATIONS)
    assert all(r["firm"] and r["gas_day"] == data["meta"]["latest_data"] for r in data["results"])
    print("[PASS] live GSH benchmarks for five locations", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
