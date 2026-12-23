#!/usr/bin/env python3
"""Check the sample and one upcoming Sydney Saturday."""
from contextlib import redirect_stdout
from datetime import datetime, timedelta
import io
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())["page"]


def check_fixture():
    rows, more = cli.parse(SAMPLE, "2027-01-02", 0)
    assert not more and len(rows) == 1
    assert rows[0]["title"] == "La Bohème" and rows[0]["category"] == "Opera"
    assert rows[0]["venue"] == "Joan Sutherland Theatre"


def main():
    check_fixture()
    print("[PASS] fixture calendar date and venue")
    today = datetime.now(cli.ZoneInfo(cli.ZONE)).date()
    day = (today + timedelta(days=7 + (5 - today.weekday()) % 7)).isoformat()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--date", day, "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5) or (code == 2 and "No listings" in data["error"]["message"]):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0 and data["meta"]["date"] == day, data
    assert data["results"] and all(r["date_label"] and r["venue"] for r in data["results"])
    print("[PASS] live Sydney Opera House calendar")


if __name__ == "__main__":
    main()
