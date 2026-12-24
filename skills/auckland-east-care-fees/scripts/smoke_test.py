#!/usr/bin/env python3
"""Check both services and the surcharge panel."""
from pathlib import Path
import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/fees.html").read_text()


def fixture():
    stamp, rows, notes = cli.parse(SAMPLE)
    assert stamp.startswith("2026-01-02") and len(rows) == 10
    assert rows[0]["rates"]["Mon – Fri 5pm – 11pm, weekends, public holidays"] == "Free"
    assert rows[3]["rates"]["Mon – Fri 7am – 5 pm"] == "$6"
    assert rows[8]["service"] == "acc" and rows[8]["rates"]["Monday – Sunday 7 am – 11 pm"] == "$12"
    assert len(notes) == 5 and notes[-1].endswith("A, B, C, D")


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.run([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert {r["service"] for r in data["results"]} == {"urgent", "acc"}
    assert data["meta"]["notes"] and data["meta"]["returned"] == data["meta"]["total"]
    print("[PASS] live Both fee tables", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
