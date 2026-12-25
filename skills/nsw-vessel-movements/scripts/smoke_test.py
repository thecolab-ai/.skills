#!/usr/bin/env python3
"""Check an offline board and one live port."""
from datetime import datetime
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T22:00:00+11:00")
SOURCE = cli.url("newcastle")


def fixture():
    head = "".join(f"<th>{x}</th>" for x in SAMPLE["header"])
    body = "".join("<tr>" + "".join(f"<td>{x}</td>" for x in r) + "</tr>" for r in SAMPLE["rows"])
    return (f'<html><link rel="canonical" href="{SOURCE}" /><table class="cols-9">'
            f'<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></html>')


def check_fixture():
    rows = cli.parse(fixture(), SOURCE, NOW)
    assert len(rows) == 3 and rows[0]["destination"] is None
    assert rows[-1]["local_date"] == "2027-01-05"
    assert rows[1]["movement"] == "Shift" and rows[1]["in_port"] == "Yes"
    print("[PASS] fixture year boundary, shift and missing destination")


def main():
    check_fixture()
    data = cli.lookup(["newcastle"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    assert data["results"] and len(data["results"]) == data["meta"]["board_total"]
    assert all(r["board_time"] and r["vessel"] for r in data["results"])
    print("[PASS] live Newcastle board entries", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
