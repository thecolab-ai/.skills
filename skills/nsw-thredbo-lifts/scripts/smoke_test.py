#!/usr/bin/env python3
"""Exercise seasonal report markup before one live lookup."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import cli

SAMPLE = (Path(__file__).parents[1] / "tests/fixtures/report.html").read_text()
NOW = datetime(2026, 12, 23, 6, tzinfo=timezone.utc)


def check_fixture():
    rows = cli.parse(SAMPLE, NOW)
    assert rows[0]["labels"][0]["tooltip"] == "Normal Operation Tomorrow"
    assert rows[0]["updated"] == "2026-12-23T16:30:00+11:00"
    assert [s["label"] for s in rows[1]["labels"]] == ["Wind Hold", "Closed"]
    assert rows[1]["hours"] == "(Open 9:45 AM - Close 3:45 PM)"
    winter = cli.parse(SAMPLE.replace("December", "July"), NOW.replace(month=7, hour=7))
    assert winter[0]["updated"].endswith("+10:00")


def main():
    check_fixture()
    print("[PASS] fixture tomorrow qualifier, concurrent labels, hours and DST")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0, data.get("error")
    assert len(data["results"]) == data["meta"]["listed"] > 0
    assert all(r["updated"] and r["labels"] for r in data["results"])
    print("[PASS] live Thredbo report dates and labels")


if __name__ == "__main__":
    main()
