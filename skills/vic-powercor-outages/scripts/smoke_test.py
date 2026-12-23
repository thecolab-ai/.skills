#!/usr/bin/env python3
"""One CitiPower and Powercor outage map request."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture map events, times and missing estimates")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data.get("error")
    rows = data["results"]
    assert len(rows) == data["meta"]["total_orders"] > 0
    assert all(r["areas"] and sum(a["customers"] for a in r["areas"]) == r["customers"] for r in rows)
    print("[PASS] live CitiPower and Powercor visible map events", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
