#!/usr/bin/env python3
"""Check cross-year notices and regular card and cash fares."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
FARES = (ROOT / "fares.html").read_text()
TRIAL = (ROOT / "trial.html").read_text()


def checks():
    adult = cli.fares(FARES)["rows"][2]
    assert adult["bee_card"] == "$3.50" and adult["cash"] == "$4.00"
    special = cli.trial(TRIAL, date(2026, 12, 24))
    assert special["rows"][0]["date_passed"] and not special["trial_ended"]
    assert special["rows"][2]["date"] == "2027-01-02"
    assert special["rows"][1]["notice"] == "Boxing Day – no bus services"


if __name__ == "__main__":
    checks()
    print("[PASS] fixture")
    output = io.StringIO()
    with redirect_stdout(output):
        code = cli.main(["--json"])
    data = json.loads(output.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif code:
        raise SystemExit(data["error"]["message"])
    else:
        regular, trial = data["results"]
        assert regular["rows"] and trial["rows"] and data["meta"]["paging_complete"]
        print("[PASS] live --json", data["meta"]["total"], trial["start"], trial["end"])
