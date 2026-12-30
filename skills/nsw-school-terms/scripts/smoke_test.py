#!/usr/bin/env python3
"""Check both divisions and a live NSW annual calendar."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/2027.html").read_text()


def fixtures():
    (east, west), updated, skipped = cli.parse(SAMPLE, 2027, date(2026, 12, 23))
    assert not skipped and updated.isoformat() == "2026-11-26"
    assert east["student_terms"][0]["start"] == "2027-02-03"
    assert west["student_terms"][0]["start"] == "2027-02-10"
    assert west["holidays"][-1]["end"] == "2028-02-04"
    assert east["development_days"][-1]["start"] == "2027-12-20"


def main():
    fixtures()
    print("[PASS] fixture calendar divisions, staff days and summer dates")
    data = cli.lookup(["2027", "--division", "eastern", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    row, = data["results"]
    assert row["division"] == "eastern" and len(row["student_terms"]) == 4
    assert len(row["holidays"]) == 5 and data["meta"]["total"] == 2
    print("[PASS] live 2027 eastern student start", row["student_terms"][0]["start"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
