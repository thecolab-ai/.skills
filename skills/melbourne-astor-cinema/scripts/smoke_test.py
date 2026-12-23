#!/usr/bin/env python3
"""Check double-feature and live iCalendar sessions."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import cli

SAMPLE = "\r\n".join(json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())["lines"])


def check_fixture():
    a, b = cli.parse(SAMPLE, cli.ZoneInfo(cli.ZONE))
    assert a["start"] == "2026-12-24T19:00:00+11:00" and a["url"].endswith("-000")
    assert b["duration"] == "PT252M" and b["title"] == "AKIRA & Ninja Scroll"


def main():
    check_fixture()
    print("[PASS] fixture calendar time and double feature")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0, data
    assert data["results"] and data["meta"]["returned"] == len(data["results"])
    assert data["meta"]["feed_last_date"] == data["results"][-1]["start"][:10]
    print("[PASS] live Astor calendar")


if __name__ == "__main__":
    main()
