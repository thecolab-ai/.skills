#!/usr/bin/env python3
"""Check accreditation grouping, GST and a live fee schedule."""
from datetime import date
from pathlib import Path
import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/fees.html").read_text()
DAY = date(2026, 12, 23)


def fixture():
    start, link, rows = cli.schedule(SAMPLE, DAY)
    assert start == "2026-07-01" and link.endswith("2026-sl1234.pdf")
    assert rows[0]["group"].startswith("Accreditation") and rows[1]["group"] is None
    assert rows[0]["gst_inclusive"] == "$1,150.00" and rows[1]["gst_exclusive"] == "$20.00"


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.run([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert len(data["results"]) == data["meta"]["total"] > 0
    assert any("NZREX" in r["section"] for r in data["results"])
    print("[PASS] live Council fees", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
