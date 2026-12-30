#!/usr/bin/env python3
"""Check marker matching offline and read the map feed once."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T12:06:00+00:00")


def check_fixture():
    rows, latest = cli.parse(SAMPLE["current"], cli.labels(SAMPLE["labels"]), NOW)
    assert rows[0]["map_label"] == "Sample Town, Sample Region" and rows[0]["start_time"] is None
    assert latest.isoformat() == "2026-12-23T23:00:00+11:00"
    assert rows[1]["customers_affected"] == 0 and rows[1]["map_label"] is None
    assert rows[1]["start_time"].endswith("+10:00") and len(rows[1]["warnings"]) == 3
    print("[PASS] map labels, elapsed times, missing fields and zero count")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", data["error"]["message"])
        return 1
    assert 0 < len(data["results"]) <= data["meta"]["total"]
    assert len(data["results"]) + sum(s.startswith("incident row") for s in data["meta"]["skipped_records"]) == data["meta"]["total"]
    assert all(r["incident_id"] and r["last_updated"] and "coordinates" not in r for r in data["results"])
    print("[PASS] live entries", data["meta"]["total"], "without labels", data["meta"]["without_label"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
