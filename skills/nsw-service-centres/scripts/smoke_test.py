#!/usr/bin/env python3
"""Check a trimmed Newcastle fixture and a single live lookup."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
SEARCH = json.loads((ROOT / "source-sample.json").read_text())
PAGE = (ROOT / "centre.html").read_text()
NOW = datetime.fromisoformat("2026-12-23T09:00:00+00:00")


def check_fixture():
    name, url, note = cli.location(SEARCH, "Newcastle", {})
    assert name == "Newcastle Service Centre" and note is None
    centre = cli.parse(PAGE.strip(), name, url, NOW)
    assert centre["address"] == "114 Parry Street Newcastle West NSW 2302"
    assert len(centre["hours"]) == 12 and centre["hours"][2]["entries"] == ["Closed – public holiday"]
    assert centre["hours"][-1]["date"] == "2027-01-03"
    print("[PASS] fixture address, holiday closure and year rollover")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["Newcastle", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live centre exit code {code}: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live centre exit code {code}: {data['error']['message']}")
        return 1
    assert data["meta"]["total_matches"] == len(data["results"]) == 1
    row = data["results"][0]
    assert row["address"] and 8 <= len(row["hours"]) <= 14
    print(f"[PASS] live {row['name']} {len(row['hours'])} days from {row['hours'][0]['date']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
