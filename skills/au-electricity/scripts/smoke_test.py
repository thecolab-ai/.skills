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
    assert data["meta"]["source_url"].endswith(".zip") and data["meta"]["complete"]
    assert [row["region"] for row in data["results"]] == list(cli.REGIONS)
    assert all(isinstance(row["total_demand_mw"], float) and
               isinstance(row["rrp_aud_per_mwh"], float) for row in data["results"])
    print("[PASS] live NEM price and demand for five regions", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
