#!/usr/bin/env python3
"""Check both published housing tables with a single live request."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path

import cli

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/housing.html").read_text()


def fixture():
    day, tables = cli.parse(PAGE, date(2026, 12, 23))
    assert day.isoformat() == "2026-06-30" and len(tables["waits"]) == 6
    assert tables["waits"]["Darwin/Casuarina"]["General"]["≥3 bedroom"] == "10+"
    assert tables["applications"]["Darwin region"]["Priority"]["Total"] == 63
    assert tables["applications"]["Katherine"]["General"]["1 bedroom"] == 200
    print("[PASS] fixture bedroom bands, list types, dates and application totals")


def main():
    fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["waits", "--json"])
    data = json.loads(out.getvalue())
    if code:
        marker = "SKIP" if code in (4, 5) else "FAIL"
        print(f"[{marker}] {data['error']['message']}")
        return int(marker == "FAIL")
    assert len(data["results"]) == data["meta"]["total_regions"] == 6
    assert all(len(r["General"]) == len(r["Priority"]) == 3 for r in data["results"])
    print(f"[PASS] live 6 urban regions, housing tables as of {data['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
