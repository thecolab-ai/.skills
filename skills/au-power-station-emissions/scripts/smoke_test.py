#!/usr/bin/env python3
"""One CER publication."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture CER publication and errors")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data
    rows = data["results"]
    assert len(rows) == data["meta"]["total"] and data["meta"]["paging_complete"]
    assert all(r["facility"] != "Corporate Total" for r in rows)
    assert all(r["facility"] and "scope1_t" in r for r in rows)
    print("[PASS] live CER facility reports", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
