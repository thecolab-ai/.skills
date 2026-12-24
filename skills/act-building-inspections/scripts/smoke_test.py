#!/usr/bin/env python3
"""Check both response shapes, then one small live inspection query."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T13:00:00+00:00")
GROUPS = [{"suburb": "Majura", "n": "1"}, {"suburb": "Majura ", "n": "1"}, {"n": "1"}]


def view(ds):
    return {"id": ds, "attribution": "Access Canberra", "rowsUpdatedAt": 1797881513,
            "columns": [{"fieldName": k, "cachedContents": {"non_null": "2", "null": str(int(ds == cli.JOBS))}}
                        for k in cli.FIELDS[ds]]}


def check_fixture():
    for ds, key in [(cli.JOBS, "jobs"), (cli.PEOPLE, "directory")]:
        updated, total, counts = cli.metadata(view(ds), ds, NOW)
        rows = cli.parse(SAMPLE[key], ds, 2, updated, counts, "majura")
        if ds == cli.JOBS:
            assert cli.suburb_query(GROUPS, "majura", total, counts) == ("suburb in ('Majura','Majura ')", 2)
            assert rows[0]["date_prepared"] == "2023-06-01" and rows[1]["prepared_before_inspection"]
        else:
            assert rows[0]["first_name"] is None and rows[0]["inspector_number"] == rows[1]["inspector_number"]
    print("[PASS] inspection and directory fixtures")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--suburb", "Forrest", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    if code:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["meta"]["suburb_rows"] == len(data["results"]) > 0
    assert all(cli.fold(r["suburb"]) == "forrest" for r in data["results"])
    print("[PASS] live Forrest", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
