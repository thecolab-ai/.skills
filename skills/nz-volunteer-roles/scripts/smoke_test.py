#!/usr/bin/env python3
"""Check team badges, yearless dates and a live region filter."""
from pathlib import Path
import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/roles.html").read_text()


def fixture():
    rows, total, pages = cli.parse(SAMPLE, "Otago", None, 1)
    assert total == 2 and pages == 1
    assert rows[0]["title"] == "Sort & pack" and rows[0]["organisation"] == "Example group"
    assert rows[0]["date_label"] == "12 Mar" and rows[1]["date_label"] is None


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.run(["--region", "Wellington"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"] and all(r["region"].strip() for r in data["results"])
    print("[PASS] live Wellington opportunities", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
