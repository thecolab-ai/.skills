#!/usr/bin/env python3
"""Check both lists offline and one live snapshot."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
PAGE = f'''<html><meta property="article:modified_time" content="{SAMPLE['modified']}">
{SAMPLE['body']}</html>'''
NOW = datetime.fromisoformat("2026-12-23T09:00:00+00:00")


def check_fixture():
    rows, totals, updated, _ = cli.parse(PAGE, NOW)
    assert updated.isoformat() == "2026-09-30" and totals == {"housing": 3642, "transfer": 1102}
    assert rows[0]["average_days"] == 207 and rows[-1]["approved_applications"] == 290
    print("[PASS] fixture totals and category values")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--category", "priority", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live housing exit {code}")
        return 0
    if code:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert {r["label"] for r in data["results"]} == {"Priority housing", "Priority transfer"}
    print("[PASS] live priority records", data["meta"]["as_at"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
