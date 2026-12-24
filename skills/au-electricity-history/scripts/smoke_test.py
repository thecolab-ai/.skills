#!/usr/bin/env python3
"""One complete NEM daily price report."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture daily price reports and failure cases")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data
    assert data["meta"]["source_url"].endswith(".zip") and data["meta"]["paging_complete"]
    assert [row["region"] for row in data["results"]] == list(cli.REGIONS)
    for row in data["results"]:
        assert row["intervals"] == 288 and row["minimum_price"]["rrp_aud_per_mwh"] <= row["maximum_price"]["rrp_aud_per_mwh"]
    print("[PASS] live NEM historical price and demand for five regions", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
