#!/usr/bin/env python3
"""Check regional medians and the Treasury report page."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path

import cli

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/housing.html").read_text()


def fixture():
    updated, rows = cli.parse(PAGE, date(2026, 12, 23))
    assert updated.isoformat() == "2026-07-10" and rows[0]["quarter_end"] == "2026-06-30"
    assert rows[0]["house_sale_aud"] == 400000 and rows[0]["unit_rent_aud"] == 350
    assert rows[1]["unit_sale_aud"] == 222000 and rows[1]["house_rent_period"] == "week"
    assert rows[2]["unit_rent_aud"] == 310 and rows[2]["unit_rent_period"] is None
    assert rows[3]["unit_sale_aud"] is None and rows[3]["house_rent_aud"] is None
    print("[PASS] fixture dates, sales, rent periods and omitted figures")


def main():
    fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code:
        marker = "SKIP" if code in (4, 5) else "FAIL"
        print(f"[{marker}] {data['error']['message']}")
        return int(marker == "FAIL")
    assert len(data["results"]) == data["meta"]["total_regions"] == 4
    assert all(r["house_sale_aud"] > 0 and r["quarter_end"] == data["meta"]["latest_data"]
               for r in data["results"])
    print(f"[PASS] live 4 regional summaries ending {data['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
