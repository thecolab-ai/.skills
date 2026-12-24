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
REQUIRED = {"registered_business_name", "licence_number", "term_of_licence", "status"}
VIEW = {"id": "f43m-3jzy", "rowsUpdatedAt": 1798007746, "attribution": "ACT Government",
        "columns": [{"fieldName": k, "cachedContents": {"non_null": "2" if k in REQUIRED else "1",
                                                       "null": "0" if k in REQUIRED else "1"}}
                    for k in cli.FIELDS]}


def check_fixture():
    date, counts = cli.metadata(VIEW, NOW)
    assert date.isoformat() == "2026-12-23T06:35:46+00:00"
    rows = cli.parse(SAMPLE, date, counts, NOW.date())
    assert rows[0]["conditions"] == SAMPLE[0]["conditions"] and rows[0]["regulatory_action"] is None
    assert rows[1]["status"] == "Expired" and rows[1]["regulatory_action"] == SAMPLE[1]["regulatory_action"]
    print("[PASS] licence terms and missing fields")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--licence", "11201111190", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live register exit {code}: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live register exit {code}: {data['error']['message']}")
        return 1
    assert data["meta"]["matched"] == len(data["results"]) > 0
    assert all(row["licence_number"] == "11201111190" for row in data["results"])
    print(f"[PASS] live licence {len(data['results'])} of {data['meta']['register_total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
