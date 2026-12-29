#!/usr/bin/env python3
"""Check Australian Athletics event dates and venues."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from datetime import date, timedelta
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())["page"]


def check_fixture():
    (wa, gold), pages = cli.parse(SAMPLE, cli.day("2027-01-01"), cli.day("2027-04-30"), 1)
    assert pages == 1 and wa["start"] == "2027-02-19" and wa["end"] == "2027-02-21"
    assert gold["level"] == "WRC" and gold["event_url"].endswith("unisport-championships/")


def main():
    check_fixture()
    print("[PASS] fixture calendar")
    today = date.today()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([str(today), "--through", str(today + timedelta(days=120)), "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0, data.get("error")
    assert data["meta"]["returned"] == len(data["results"]) > 0
    assert all(r["title"] and r["start"] <= r["end"] for r in data["results"])
    print("[PASS] live athletics listings")


if __name__ == "__main__":
    main()
