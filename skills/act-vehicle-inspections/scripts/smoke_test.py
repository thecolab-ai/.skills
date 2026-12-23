#!/usr/bin/env python3
"""Check a trimmed register fixture and one live district lookup."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T09:00:00+00:00")
VIEW = {"id": "urej-vanz", "rowsUpdatedAt": 1797949838,
        "license": {"name": "Creative Commons Attribution 4.0 International"},
        "columns": [{"fieldName": k, "cachedContents": {"non_null": "4", "null": "0"}}
                    for k in ("authorised_inspection_station", "address")]}


def check_fixture():
    count, timestamp = cli.roster(VIEW, NOW)
    assert count == len(SAMPLE) and timestamp.isoformat() == "2026-12-22T14:30:38+00:00"
    rows = cli.parse(SAMPLE, count, NOW)
    assert rows[0]["name"] == "Loomtownz Motor Service" and rows[0]["telephone"] is None
    assert rows[0]["district"] == "Canberra Central" and rows[0]["longitude"] == 149.175988942932
    print("[PASS] fixture roster, coordinates and missing phone")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--district", "Weston Creek", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live directory exit code {code}: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live directory exit code {code}: {data['error']['message']}")
        return 1
    assert data["meta"]["matched"] == len(data["results"]) > 0
    assert all(r["district"] == "Weston Creek" and r["address"] for r in data["results"])
    print(f"[PASS] live Weston Creek {len(data['results'])} of {data['meta']['directory_total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
