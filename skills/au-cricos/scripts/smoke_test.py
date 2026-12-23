#!/usr/bin/env python3
"""Check a trimmed CRICOS snapshot before reading the live export."""
import io
import json
import zipfile
from datetime import date
from pathlib import Path

import cli

DIR = Path(__file__).resolve().parents[1] / "tests/fixtures"
TODAY = date(2026, 12, 23)


def resource():
    return json.loads((DIR / "resource.json").read_text())


def archive(change=None):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name in ("Courses", "Course Locations"):
            data = (DIR / (name.lower().replace(" ", "-") + ".csv")).read_bytes()
            if change and change[0] == name:
                assert change[1] in data
                data = data.replace(change[1], change[2], 1)
            z.writestr(f"CRICOS {name}.csv", data)
    return out.getvalue()


def fixtures():
    assert cli.snapshot(resource(), TODAY)[0] == "2026-12-01"
    data = archive()
    row = cli.parse(data, "001961J")
    assert row["CRICOS Provider Code"] == "00025B" and row["Duration (Weeks)"] == "156"
    assert row["Estimated Total Course Cost"] == "$146,765.00"
    assert [r["Location City"] for r in row["locations"]] == ["GATTON", "ST LUCIA"]
    assert cli.parse(data, "111262K")["Expired"] == "Yes"
    assert cli.parse(data, "088932F")["locations"] is None
    assert cli.parse(data, "004794F")["locations"][0]["Location State"] is None


def main():
    fixtures()
    print("[PASS] fixture provider, expiry, published cost and location gaps")
    data = cli.lookup(["001961J", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    row, = data["results"]
    assert row["CRICOS Course Code"] == "001961J" and row["CRICOS Provider Code"] == "00025B"
    assert data["meta"]["location_rows"] == len(row["locations"] or [])
    print("[PASS] live CRICOS snapshot", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
