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
VIEW = {"id": "5g9m-zdfa", "rowsUpdatedAt": 1789711951,
        "license": {"name": "Creative Commons Attribution 4.0 International"},
        "columns": [{"fieldName": k, "cachedContents": {"non_null": "2" if k == "radiation_licence" else "3"}}
                    for k in cli.FIELDS]}


def check_fixture():
    date, counts = cli.metadata(VIEW, NOW)
    assert date.isoformat() == "2026-09-18T06:12:31+00:00"
    rows = {r["reg_no"]: r for r in cli.parse(SAMPLE, date, counts, NOW.date())}
    assert rows["VP069"]["radiation_licence"] is None
    assert rows["VP008"]["registration_expiry_date"] == "2027-06-30"
    assert rows["VP052"]["suburb"] == "BELCONNEN"
    print("[PASS] fixture registration dates, suburb and missing licence")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--suburb", "Belconnen", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live register exit {code}: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live register exit {code}: {data['error']['message']}")
        return 1
    assert data["meta"]["matched"] == len(data["results"]) > 0
    assert all(row["suburb"] == "BELCONNEN" for row in data["results"])
    print(f"[PASS] live Belconnen {len(data['results'])} of {data['meta']['register_total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
