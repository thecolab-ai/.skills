#!/usr/bin/env python3
"""Check dated and undated VCNZ fees."""
from datetime import date
from pathlib import Path
import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/fees.html").read_text()


def fixture():
    rows, skipped = cli.schedule(SAMPLE, date(2026, 12, 1))
    assert not skipped and len(rows) == 4
    assert rows[0]["practising_year"] == "2026 – 2027" and rows[0]["gst_inclusive"] == "$10"
    assert rows[-1]["practising_year"] == "2027 – 2028" and rows[-1]["gst_inclusive"] == "$15"
    assert rows[1]["practising_year"] is None and rows[1]["gst_exclusive"] == "$8.70"


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.run([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert len(data["results"]) == data["meta"]["total"] > 0
    assert any(r["section"] == "apc" for r in data["results"])
    print("[PASS] live Council fees", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
