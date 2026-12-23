#!/usr/bin/env python3
"""One daily storage report."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture storage report and errors")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data
    rows = data["results"]
    assert rows and len(rows) == data["meta"]["total"]
    assert rows[0]["gas_day"] == data["meta"]["latest_data"]
    print("[PASS] live storage levels", data["meta"]["latest_data"], len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
