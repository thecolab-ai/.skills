#!/usr/bin/env python3
"""Check local status selection and live registry coverage."""
from datetime import date
import json
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "tests/fixtures/studies.json").read_text())


def fixture():
    doc = cli.parse(DATA, date(2026, 12, 22), "", "", {})
    row, = doc["results"]
    assert row["nct_id"] == "NCT00000001" and row["verification_at_least_12_months_old"]
    first, other = row["locations"]
    assert first["recruiting_rows"] == 2 and first["other_statuses"] == ["COMPLETED"]
    assert other["facility"] is None and not doc["meta"]["partial"]
    assert doc["meta"]["total_studies_scanned"] == 2 and doc["meta"]["returned"] == 1


def main():
    fixture()
    print("[PASS] fixture")
    doc = cli.run([])
    if "error" in doc:
        skip = doc["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", doc["error"]["message"])
        return 0 if skip else 1
    m = doc["meta"]
    assert len(doc["results"]) == m["returned"] <= m["total_studies_scanned"]
    assert doc["results"] or (m["total_studies_scanned"] == 0 and "No studies listed" in m["note"])
    assert all(r["locations"] for r in doc["results"])
    print("[PASS] live", m["latest_data"], m["returned"], "of", m["total_studies_scanned"], "skips", m["skipped_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
