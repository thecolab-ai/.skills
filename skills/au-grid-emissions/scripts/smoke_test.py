#!/usr/bin/env python3
"""One daily CDEII report."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture CDEII report and errors")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data
    rows = data["results"]
    assert len(rows) == 6 and data["meta"]["complete"]
    assert rows[0]["settlement_date"] == data["meta"]["latest_data"]
    assert {r["region"] for r in rows} == set(cli.REGIONS)
    print("[PASS] live CDEII generation intensity", data["meta"]["issued_at"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
