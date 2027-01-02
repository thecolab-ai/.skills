#!/usr/bin/env python3
"""Check the saved tables, then all four current tables live."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from unittest.mock import patch

import cli
import schedules
from offline import ask, saved

NAMES = {"asset-thresholds-current": "asset-current", "at-1-july-2025-02": "asset-2025", "at-1-july-2005-03": "income-2005",
         "income-from-assets-exemption-current": "income-current", "personal-allowances-current-01": "allowances-current",
         "at-1-april-2025-01": "allowances-2025", "allowable-gifting-amounts-current": "gifting-current",
         "at-1-july-1993-01": "gifting-1993"}
PAGES = {cli.FOLDER + page + ".html": saved(name + ".html") for page, name in NAMES.items()}


def figures(result):
    return [[(r["category"], r["detail"], a["nzd"], a["period"]) for a in r["amounts"]] for g in result["groups"] for r in g["rows"]]


def fixture():
    with patch.object(schedules, "today", lambda: date(2026, 12, 30)):
        assets, income, allowances, gifting = ask(cli, PAGES, "get", "all")["results"]
    assert figures(assets)[2:] == [[("Couple (one partner in care)", "House and car not exempt", 300811.0, None)],
                                   [("Couple (one partner in care)", "House and car exempt", 164731.0, None)]]
    assert [row[0][2] for row in figures(income)] == [1306.0, 2612.0, 3918.0]
    personal, clothing = figures(allowances)
    assert [a[2:] for a in personal] == [(58.34, "per week"), (65.16, "per week"), (65.18, "per week")]
    assert clothing == [("Clothing Allowance", None, 365.92, "per year")]
    assert [a[2:] for a in figures(gifting)[0]] == [(8500.0, "per year"), (42500.0, "over the previous 5 years")]


def main():
    fixture()
    print("[PASS] fixture tables")
    out = io.StringIO()
    with redirect_stdout(out):
        cli.main(["get", "all", "--json"])
    data = json.loads(out.getvalue())
    reasons = [data["error"]["message"]] if "error" in data else [f["reason"] for f in data["meta"]["failed"]]
    if reasons:
        outage = all(r.startswith("network error") for r in reasons)
        print("[SKIP]" if outage else "[FAIL] live", "; ".join(reasons))
        return 0 if outage else 1
    assert len(data["results"]) == 4 and not data["meta"]["partial"]
    assert all(r["effective_from"] >= "2026-04-01" for r in data["results"])
    print("[PASS] live current tables, newest from", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
