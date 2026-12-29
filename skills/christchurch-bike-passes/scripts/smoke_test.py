#!/usr/bin/env python3
"""Check pass and hire columns on trimmed and public HTML."""
from datetime import date
from pathlib import Path
import cli

DIR = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE, TERMS, DETAIL = [(DIR / f"{n}.html").read_text(encoding="utf-8") for n in ("bike", "terms", "chaperone")]
TODAY = date(2026, 12, 23)


def fixtures():
    rows, skipped = cli.catalogue(PAGE, TODAY)
    assert not skipped and len(rows) == 7
    assert rows[0]["rates_nzd"]["Youth 10–17"] == "$62"
    assert rows[1]["rates_nzd"] == {"Whole pass": "$250"} and "Extra youths $30" in rows[1]["details"]
    assert rows[4]["rates_nzd"]["Adult 18+"] == "$55 per fortnight (total $1,430)"
    assert rows[-1]["rates_nzd"]["Youth"] == "$30 per hour"
    assert "high-school" in cli.conditions(PAGE, TERMS)[0]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
            raise SystemExit(0)
        raise SystemExit(data["error"]["message"])
    assert data["meta"]["returned"] == data["meta"]["total"] > 0 and not data["meta"]["partial"]
    assert all(r["rates_nzd"] for r in data["results"])
    print("[PASS] live riding and hire", data["meta"]["total"])
