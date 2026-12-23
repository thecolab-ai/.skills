#!/usr/bin/env python3
"""Check a storage response and one live request."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-06-05T09:00:00+00:00")


def check_fixture():
    stamp, rows = cli.parse(SAMPLE, NOW)
    assert len(rows) == 5 and stamp.hour == 8
    assert rows[0]["current"] == {"capacity_ml": 400, "storage_ml": 200, "percent_full": 50}
    assert rows[1]["current"]["storage_ml"] == 0
    assert rows[-1]["last_year"]["percent_full"] == 88
    print("[PASS] fixture combined, published zero and prior year")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live storage exit code {code}: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live storage exit code {code}: {data['error']['message']}")
        return 1
    assert data["meta"]["matched"] == len(data["results"]) == 5
    assert data["meta"]["paging_complete"] and data["meta"]["latest_data"]
    assert data["results"][0]["name"] == "Total"
    print(f"[PASS] live four sources and total at {data['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
