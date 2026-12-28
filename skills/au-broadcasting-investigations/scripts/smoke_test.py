#!/usr/bin/env python3
"""Check multiline findings and a past publication year."""
from datetime import date
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def payload(rows):
    out = cli.io.StringIO(newline="")
    cli.csv.writer(out).writerows(rows)
    return out.getvalue()


def fixture():
    bounds = (4, ["15/12/2026", "08/12/2026"], ["08/12/2026", "27/11/2026"])
    doc = cli.parse(payload(SAMPLE), bounds, "2026", "freya fires up", date(2026, 12, 23), {})
    assert doc["meta"]["returned"] == 2 and not doc["meta"]["partial"]
    first, second = doc["results"]
    assert first["issue"] is None and first["station_or_licensee"] != second["station_or_licensee"]
    assert first["findings"].startswith("No Breach") and "\nBreach" in first["findings"]
    assert second["report_published"] == "2026-12-08"


def main():
    fixture()
    print("[PASS] fixture")
    doc = cli.lookup(["tv", "2025"])
    if "error" in doc:
        error = doc["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = doc["meta"]
    assert 0 < m["returned"] == len(doc["results"]) == m["year_count"] <= m["total"]
    assert all(r["report_published"].startswith("2025-") for r in doc["results"])
    print("[PASS] live TV", m["returned"], "of", m["total"], "skipped", m["skipped_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
