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
VIEW = [{"count": "4", "count_suburb": "3", "count_state": "3", "count_postcode": "3",
         "max_updated_at": "2026-12-23T07:09:23.247Z"}]


def check_fixture():
    rows = cli.parse(SAMPLE, VIEW[0], NOW)
    bar = [r for r in rows if r["licencenumber"] == "13009254"]
    assert {r["suburb"] for r in bar} == {"Braddon", None}
    assert all(r["past_expiry_date"] and r["dateexpiry"] == "2026-11-30" for r in bar)
    assert sum(r["past_expiry_date"] for r in rows) == 2
    print("[PASS] repeated licence number and past date markers")
def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--suburb", "Kingston", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live register exit {code}: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live register exit {code}: {data['error']['message']}")
        return 1
    assert data["meta"]["matched"] == len(data["results"]) > 0
    assert all(row["suburb"] == "Kingston" for row in data["results"])
    print(f"[PASS] live Kingston {len(data['results'])} of {data['meta']['register_total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
