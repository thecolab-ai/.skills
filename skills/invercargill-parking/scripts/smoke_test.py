#!/usr/bin/env python3
"""Check council parking rows and a live read from the same page."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/city.html").read_text(encoding="utf-8")


def check_fixture():
    data = cli.parse(SAMPLE)
    hours, bands = data["street"]
    assert hours["rows"][1] == ["Saturday", "9am – 3pm"]
    assert bands["rows"][1] == ["Second 30 minutes (each day): $3.20/hour"]
    assert "must register" in bands["notes"][0] and "70 cents" in bands["notes"][1]
    payment, rates = data["lots"]
    assert "Level 8 free for 90 mins" in payment["rows"][4][-1]
    assert payment["notes"][0].startswith("*Height restrictions")
    assert rates["rows"][1][0].endswith("max daily charge $9")
    assert rates["rows"][1][1] == "Zone G"
    assert all(row[2] == "$2.40 per hour flat charge Minimum charge 60 cents" for row in rates["rows"])


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: paid hours, conditions, merged fees and exceptions")
    try:
        data = cli.lookup("lots")
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        assert data["meta"]["partial"] and data["meta"]["paging_complete"]
        assert data["meta"]["row_count"] >= 13 and data["meta"]["currency"] == "NZD"
        print("[PASS] live payment and fee rows", data["meta"]["row_count"])
