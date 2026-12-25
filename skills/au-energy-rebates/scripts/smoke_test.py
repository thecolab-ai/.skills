#!/usr/bin/env python3
"""One rebate directory lookup."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture rebate directory report and errors")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["NSW", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data
    rows = data["results"]
    assert rows and data["meta"]["paging_complete"] and data["meta"]["pages"] >= 2
    assert all("NSW" in r["locations"] and r["url"].startswith(cli.SOURCE_URL + "/") for r in rows)
    print("[PASS] live rebate directory", data["meta"]["total"], "listings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
