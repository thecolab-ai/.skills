#!/usr/bin/env python3
"""One Queensland rebate page."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture Queensland rebate and errors")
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
    assert len(rows) == 2 and all(r["gst"] == "inclusive" for r in rows)
    print("[PASS] live Queensland energy rebate", data["meta"]["latest_data"], len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
