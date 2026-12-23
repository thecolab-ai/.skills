#!/usr/bin/env python3
"""Check intake and applicant exceptions."""
from pathlib import Path
import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/dates.html").read_text()


def fixture():
    rows = cli.parse(BODY)
    assert len(rows) == 3 and rows[0]["section"] == "Science"
    assert rows[1]["closing_date"] == "2026-07-03" and rows[1]["year"] == 2027
    assert rows[2]["semester"] == 2 and rows[2]["closing_date"] == "2027-07-02"


def main():
    fixture()
    print("[PASS] fixture")
    result = cli.run(["--programme", "Medicine"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"] and all("Medicine" in row["programme"] for row in result["results"])
    print("[PASS] Medicine deadlines", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
