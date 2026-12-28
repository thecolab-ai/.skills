#!/usr/bin/env python3
"""Check both lists offline and a bounded live group query."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T09:00:00+00:00")
SUMMARY = {"count": str(len(SAMPLE)), "max_updated_at": SAMPLE[0][":updated_at"]}


def check_fixture():
    rows, _ = cli.parse(SAMPLE, SUMMARY, NOW)
    assert sum(r["acttaxonid"] == "2145" for r in rows) == 2
    assert next(r for r in rows if r["sourcelist"] == "TNSL")["dateoflisting"] == "2023-04-14"
    print("[PASS] fixture repeated taxon and listing date")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--group", "Bird", "--list", "threatened", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live species listing exit {code}")
        return 0
    if code:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["meta"]["matched"] == len(data["results"]) > 0
    assert all(r["category"] == "Bird" and r["list"] == "Threatened" for r in data["results"])
    print("[PASS] live threatened bird entries", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
