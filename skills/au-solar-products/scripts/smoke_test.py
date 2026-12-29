#!/usr/bin/env python3
"""One CER product file."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture CER product report and errors")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["inverter", "AS4777", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data
    rows = data["results"]
    assert rows and data["meta"]["file_rows"] >= data["meta"]["total"]
    assert all("AS4777" in r["Model Number"].upper() for r in rows)
    print("[PASS] live inverter file", data["meta"]["file_rows"], data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
