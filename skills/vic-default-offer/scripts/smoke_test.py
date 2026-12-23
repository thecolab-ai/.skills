#!/usr/bin/env python3
"""Read the current Victorian tariff tables."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture VDO prices and errors")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data.get("error")
    rows = data["results"]
    assert data["meta"]["complete"] and len(rows) == 20
    assert {r["zone"] for r in rows} == set(cli.ZONES.values())
    assert all(r["usage"] and float(r["daily_supply_aud"]) > 0 for r in rows)
    print("[PASS] live VDO tariffs", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
