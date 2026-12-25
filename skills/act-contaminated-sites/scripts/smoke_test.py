#!/usr/bin/env python3
"""Check register parsing offline and one live lookup."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T09:00:00+00:00")
VIEW = {"id": "ecgf-jdca", "rowsUpdatedAt": 1780457481,
        "license": {"name": "Creative Commons Attribution 4.0 International"},
        "columns": [{"fieldName": k, "cachedContents": {"non_null": "3" if k.endswith("_current") else "4"}}
                    for k in cli.FIELDS]}


def check_fixture():
    date, counts = cli.metadata(VIEW, NOW)
    assert date.isoformat() == "2026-06-03T03:31:21+00:00"
    rows = {r["id"]: r for r in cli.parse(SAMPLE, date, counts)}
    assert rows["7497"]["division_current"] is None
    assert rows["6539"]["block_current"] == "14+15+16+17+18"
    assert rows["7408"]["division_current"] == "Strathnairn"
    print("[PASS] fixture current, missing and multi-block sites")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--place", "Kingston", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live register exit {code}: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live register exit {code}: {data['error']['message']}")
        return 1
    assert data["meta"]["matched"] == len(data["results"]) > 0
    assert all(any(row[k] == "Kingston" for k in cli.PLACES) for row in data["results"])
    print(f"[PASS] live Kingston {len(data['results'])} of {data['meta']['register_total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
