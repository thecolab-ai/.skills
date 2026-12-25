#!/usr/bin/env python3
"""Check both EPA formats and a live agreement type lookup."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-24T11:00:00+11:00")


def summary(rows):
    return {"count": str(len(rows)), "max_updated_at": rows[0][":updated_at"]}


def check_fixture():
    auth = SAMPLE[cli.AUTH]
    rows, _ = cli.parse(auth, summary(auth), cli.AUTH, NOW)
    assert sum(r["number"] == "1021" for r in rows) == 2
    assert rows[-1]["past_end_date"] is False
    agreements = SAMPLE[cli.AGREE]
    rows, _ = cli.parse(agreements, summary(agreements), cli.AGREE, NOW)
    assert rows[0]["past_end_date"] and rows[0]["warnings"]
    print("[PASS] fixture repeated number and conflicting dates")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["agreements", "--activity", "Wastewater Reuse", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live EPA register exit {code}")
        return 0
    if code:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["meta"]["matched"] == len(data["results"]) > 0
    assert all("wastewater reuse" in r["activity"].lower() for r in data["results"])
    print("[PASS] live EPA wastewater reuse entries", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
