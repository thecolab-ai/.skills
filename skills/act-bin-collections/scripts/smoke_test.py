#!/usr/bin/env python3
"""Check an example month and one live calendar page."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli


def blanks(first, last):
    return "".join(f'<td class="date"><a class="dateLink" href="?SQ_CALENDAR_DATE=2026-12-{day:02d}">'
                   f'{day}</a></td>' for day in range(first, last + 1))


ROOT = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
PAGE = (ROOT / "source-sample.html").read_text().replace("<!-- intervening days -->", blanks(2, 25))
PAGE = PAGE.replace("<!-- remaining days -->", blanks(27, 31))
NOW = datetime.fromisoformat("2026-12-12T10:12:00+11:00")


def check_fixture():
    rows, meta = cli.parse(PAGE, "Dunlop", NOW.date().replace(day=1), NOW)
    assert len(rows) == 2 and meta["page_notices"] == ["Example change"]
    dates = rows[0]["dates"]
    assert dates[0]["past"] and dates[0]["bins"] == ["General waste bin", "Recycling bin"]
    assert dates[1] == dict(date="2026-12-26", day="Saturday", past=False, bins=["FOGO Bin"])
    print("[PASS] fixture zones, two-bin day, weekend change and FOGO")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["Lyneham", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live calendar exit code {code}: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live calendar exit code {code}: {data['error']['message']}")
        return 1
    assert data["meta"]["matched_zones"] == len(data["results"]) == 2
    assert all(r["zone"] and r["dates"] for r in data["results"])
    print(f"[PASS] live Lyneham zones in {data['meta']['calendar_month']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
