#!/usr/bin/env python3
"""One complete WEM SCADA report."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture dispatch reports and failure cases")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data
    meta = data["meta"]
    assert meta["source_url"].endswith(".json") and meta["complete"] and meta["intervals"] == 288
    assert len(data["results"]) == meta["total"] >= cli.MIN_FACILITIES
    assert all(r["facility"] and r["signed_mwh"] for r in data["results"])
    print("[PASS] live WEM facilities", meta["total"], meta["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
