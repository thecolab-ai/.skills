#!/usr/bin/env python3
"""One monthly project report."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture project report and errors")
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
    assert all(r["fuel"] and r["mw"] for r in rows)
    assert all(r["name"] or (r["stage"] == "approved" and r["code"] in data["meta"]["unnamed_codes"])
               for r in rows)
    print("[PASS] live CER project tables", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
