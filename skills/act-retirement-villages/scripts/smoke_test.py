#!/usr/bin/env python3
"""Check directory parsing offline and one live lookup."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T09:00:00+00:00")
VIEW = {"id": "7qrk-iwxd", "rowsUpdatedAt": 1797705091, "attribution": "Access Canberra",
        "columns": [{"fieldName": k, "cachedContents": {"non_null": "1" if k == "operator" else "2",
                                                       "null": "1" if k == "operator" else "0"}}
                    for k in cli.FIELDS]}


def check_fixture():
    date, size, counts = cli.metadata(VIEW, NOW)
    assert date.isoformat() == "2026-12-19T18:31:31+00:00"
    rows, skipped = cli.parse(SAMPLE, date, size, counts)
    assert not skipped
    assert rows[0]["street"] == "123 Fiction Street" and rows[0]["village_name"] == "Example Court"
    assert rows[1]["operator"] is None and rows[1]["suburb"] == "SAMPLE HILL"
    assert "2999" not in json.dumps(rows)
    print("[PASS] fixture street, missing operator and whitespace")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--suburb", "Page", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live directory exit {code}: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live directory exit {code}: {data['error']['message']}")
        return 1
    assert data["meta"]["matched"] == len(data["results"]) > 0
    assert all(row["suburb"] == "PAGE" for row in data["results"])
    print(f"[PASS] live Page {len(data['results'])} of {data['meta']['directory_total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
