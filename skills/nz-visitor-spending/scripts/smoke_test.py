#!/usr/bin/env python3
"""Check category joins offline, then one live MBIE summary."""
from datetime import date
import json
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
BODY = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))


def fixtures():
    published, dates, series = cli.periods(BODY, date(2026, 12, 4))
    assert published == date(2026, 12, 1) and dates == ["2026-09-30"]
    rows, skipped = cli.parse(series, dates[0])
    assert len(rows) == 4 and not skipped
    assert rows[1]["category"] == "Example market" and rows[1]["total_spend_nzd"] == 11
    assert rows[1]["mean_spend_per_visitor_nzd"] == 21 and rows[1]["median_stay_days"] == 71
    assert rows[2]["category"] == "All purposes" and rows[2]["mean_stay_days"] == 60


def main():
    fixtures()
    print("[PASS] fixture totals and reordered categories")
    data = cli.lookup(["--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert not data["meta"]["partial"], data["meta"]["skipped"]
    assert {r["breakdown"] for r in data["results"]} == cli.GROUPS.keys()
    print("[PASS] live year ended", data["meta"]["year_ended"], "categories", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
