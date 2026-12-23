#!/usr/bin/env python3
"""Test catalogue and workbook changes without network access."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, archive, fixtures

DATA = {"success": True, "result": {"count": 1, "results": [SAMPLE["package"]]}}
BOOK = archive(SAMPLE)


def invoke(code, body=BOOK, data=DATA, suburb="7310", month="2026-08"):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_json", side_effect=[data]), patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=[body if isinstance(body, Exception) else (body, "", "")]):
        assert cli.main([month, suburb, "--json"]) == code, out.getvalue()
    d = json.loads(out.getvalue())
    if code:
        assert d["results"] == [] and d["error"]["code"] == code
    return d


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    data = invoke(0)
    assert data["meta"]["latest_data"] == "2026-08" and data["meta"]["active_sheet_rows"] == 3
    assert data["results"][0]["weekly_rent_aud"] == 251.25 and data["results"][0]["bond_aud"] == 1005
    assert data["meta"]["source_url"].endswith("august-2026.xlsx")
    december = SAMPLE["december"]
    catalog = deepcopy(DATA)
    catalog["result"]["results"][0]["resources"] = [december["resource"]]
    sheet = archive({**SAMPLE, "rows": december["rows"]})
    clean = invoke(0, sheet, catalog, "7000", "2025-12")
    assert clean["meta"]["state_conflicts_in_sheet"] == 1 and "state" in clean["meta"]["warning"]
    assert clean["results"][0]["state"] == "Tasmania" and not clean["results"][0]["state_conflict"]
    for place in ("7250", "West Launceston"):
        row, = invoke(0, sheet, catalog, place, "2025-12")["results"]
        assert row["state"] == "New South Wales" and row["state_conflict"] and row["bedrooms"] == 6
    invoke(2, suburb="Hobart")
    invoke(2, suburb="4000")
    invoke(2, month="2026-13")
    invoke(6, month="2026-07")
    invoke(6, data={"success": True, "result": {**DATA["result"], "count": 2}})
    wrong = deepcopy(DATA)
    wrong["result"]["results"][0]["resources"][0]["url"] = "https://invalid.invalid/report.xlsx"
    invoke(6, data=wrong)
    altered = deepcopy(SAMPLE)
    altered["headers"][4] = "Monthly Rent"
    invoke(6, archive(altered))
    for k, v in (("F", "44123"), ("E", ""), ("E", "450.005"), ("B", ""), ("H", "many")):
        altered = deepcopy(SAMPLE)
        altered["rows"][0][k] = v
        invoke(6, archive(altered))
    invoke(6, BOOK[:-20])
    invoke(6, archive({**SAMPLE, "rows": []}))
    invoke(4, data=cli.nzfetch.Blocked("challenge"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    assert invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))["error"]["retry_after"] == "60"
    report["checks"].extend(["catalogue", "active_sheet", "lodgement_month", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
