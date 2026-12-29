#!/usr/bin/env python3
"""One complete NEM dispatch report."""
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
    meta = data["meta"]
    assert meta["source_url"].endswith(".zip") and meta["paging_complete"] and meta["partial"]
    assert sum(row["unit_count"] for row in data["results"]) == meta["scada_units"]
    assert meta["matched_units"] > 0 and meta["generator_list_url"] == cli.GENERATORS
    print("[PASS] live NEM unit power", meta["scada_units"], meta["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
