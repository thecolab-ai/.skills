#!/usr/bin/env python3
"""Check split intake dates, fee units and a live Ara page."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / "tests/fixtures/index.xml").read_text()
PAGE = (ROOT / "tests/fixtures/programme.html").read_text()


def fixture():
    entries, skipped, _ = cli.catalogue(INDEX)
    assert not skipped
    assert len(entries) == 2
    row, _ = cli.detail(PAGE, entries[0])
    assert row["fees"][0]["fields"]["Domestic Fee"] == "$7,808 - $8,400 per year"
    assert row["fees"][0]["fields"]["Valid To"] == "December 31, 2027"
    assert [r["start_date"] for r in row["intakes"]] == ["2027-02-15", "2027-07-19"]
    assert row["intakes"][1]["campus"] == "Madras Street Campus"


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.run(["--programme", "nz2612-civl"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    row, = data["results"]
    assert row["reference"] == "NZ2612-CIVL" and (row["intakes"] or row["fees"])
    print("[PASS] live", row["reference"], "fee blocks", len(row["fees"]), "intake cards", len(row["intakes"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
