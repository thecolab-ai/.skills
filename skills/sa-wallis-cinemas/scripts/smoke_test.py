#!/usr/bin/env python3
"""Exercise offline session attributes and one published Wallis day."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path

import cli

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/sessions.html").read_text()


def fixture():
    first, second = cli.parse(PAGE, date(2026, 12, 24))
    assert first["film"] == "A & B" and first["time"] == "13:20"
    assert first["labels"] == ["Closed Caption"] and first["zone"] == "Australia/Adelaide"
    assert second["labels"] == [] and second["zone"] == "Australia/Melbourne"
    print("[PASS] fixture time, entities, feature labels and local zones")


def main():
    fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--day", "1", "--json"])
    data = json.loads(out.getvalue())
    if code:
        marker = "SKIP" if code in (4, 5) else "FAIL"
        print(f"[{marker}] {data['error']['message']}")
        return int(marker == "FAIL")
    rows = data["results"]
    meta = data["meta"]
    assert len(rows) == meta["total_sessions"] == meta["matched_sessions"]
    if rows:
        assert all(r["film"] and r["time"] and r["date"] == meta["latest_data"] for r in rows)
    else:
        assert cli.NO_FILMS in meta["note"] and meta["paging_complete"]
    print(f"[PASS] live {len(rows)} Wallis sessions for {meta['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
