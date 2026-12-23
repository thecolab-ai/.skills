#!/usr/bin/env python3
"""Probe the monthly summary and one postcode export."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture CER summaries, CSVs and error paths")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["solar", "3029", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data
    row = data["results"][0]
    assert row["month"] == data["meta"]["latest_data"][:7]
    assert row["postcode"] == "3029" and row["total_installations"] >= row["month_installations"] >= 0
    assert data["meta"]["complete"] and data["meta"]["postcode_rows"] > 2000
    print("[PASS] live solar postcode and national reconciliation", row["month"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
