#!/usr/bin/env python3
"""Offline checks for the RTA workbook and command."""
import io
import json
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import TODAY, fixtures, workbook


def invoke(source, code, postcode="4000", today=TODAY):
    out = io.StringIO()
    with patch.object(cli, "datetime") as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[source if isinstance(source, Exception)
                                                                  else (source, "", cli.URL)]):
        clock.now.return_value.date.return_value = today
        assert cli.main([postcode, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    sample = workbook()
    assert invoke(sample, 0)["meta"]["complete"]
    zero = workbook(("sheet3", ">548<", ">0<"))
    assert invoke(zero, 0)["results"][0]["new_bonds_lodged"] == 0
    for postcode in ("9999", "Brisbane", "--bad"):
        invoke(sample, 2, postcode)
    for change in (("sharedStrings", "Dwelling", "Bedrooms"),
                   ("sharedStrings", "Flat 1", "Flat 2"),
                   ("sheet2", "BK9", "BL9"), ("sheet3", ">2026<", ">2025<"),
                   ("sheet1", ">46296<", ">46291<"), ("sheet2", ">625<", ">0<"),
                   ("sheet3", ">4000<", ">4001<"), ("sheet2", "</ns0:row>", "")):
        invoke(workbook(change), 6)
    for bad in (b"", b"<html>blocked</html>", sample[:-50]):
        invoke(bad, 6)
    invoke(sample, 6, today=date(2027, 3, 5))
    invoke(sample, 6, today=date(2026, 9, 20))
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    invoke(cli.nzfetch.Blocked("blocked"), 4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
    assert invoke(limited, 4)["error"]["retry_after"] == "30"
    report["checks"].extend(["quarter", "nulls", "postcode", "changed_workbook", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
