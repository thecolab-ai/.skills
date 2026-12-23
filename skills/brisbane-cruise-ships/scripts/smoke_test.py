#!/usr/bin/env python3
"""Check schedule parsing offline and probe the live unpaged feed once."""
import json
import sys
from datetime import date, datetime
from pathlib import Path

import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = cli.parse(data, date(2026, 12, 31))
    assert len(rows) == 1 and rows[0]["ship"] == "Example 0"
    assert rows[0]["arrival"] == "2027-01-09T07:30+10:00"
    assert rows[0]["departure"] == "2027-01-10T00:30+10:00"
    return data


def main():
    fixture()
    print("[PASS] fixture wharf selection and overnight local times")
    try:
        feed = cli.nzfetch.fetch_json(cli.URL, timeout=12, max_bytes=3_000_000)
        calls = cli.parse(feed, datetime.now(cli.AEST).date())
    except (ValueError, cli.nzfetch.UnexpectedReply) as exc:
        print("[FAIL]", exc)
        return 1
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
        return 0
    assert len(calls) > 1 and all(r["wharf"] == "BICT" for r in calls)
    assert calls[-1]["arrival"].endswith("+10:00")
    print("[PASS] live BICT schedule", len(calls), "entries")
    return 0


if __name__ == "__main__":
    sys.exit(main())
