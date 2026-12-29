#!/usr/bin/env python3
"""One monthly battery report."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture battery report and errors")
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
    assert {r["stage"] for r in rows} == set(cli.STAGES.values())
    assert all(r["name"] and r["power_mw"] and r["storage_mwh"] for r in rows)
    print("[PASS] live CER battery tables", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
