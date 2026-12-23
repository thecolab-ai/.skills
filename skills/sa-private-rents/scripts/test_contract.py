#!/usr/bin/env python3
"""Offline quarter selection, incomplete workbook and network cases."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures, workbook


def invoke(code, place="5118", rows=None, failure=None, now=datetime(2026, 12, 23), cut=False):
    body = workbook(SAMPLE["rows"] if rows is None else rows)
    item = dict(SAMPLE["resource"], size=len(body))
    package = dict(success=True, result=dict(id=cli.PACKAGE, num_resources=2,
                   resources=[item, dict(item, name="Private Rental Report 2026-03")]))
    out = io.StringIO()
    with patch.object(cli, "datetime") as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_json", return_value=package, side_effect=failure), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body[:50] if cut else body, "", item["url"])):
        clock.now.return_value = now
        assert cli.main([place, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    meta = invoke(0)["meta"]
    assert meta["stale"] and meta["complete"] and meta["returned"] == 2
    assert meta["latest_data"] == "2026-06-30" and meta["source_url"] == SAMPLE["resource"]["url"]
    assert not invoke(0, now=datetime(2026, 8, 11))["meta"]["stale"]
    invoke(2, "5999")
    invoke(2, "123")
    invoke(6, cut=True)
    invoke(6, now=datetime(2026, 6, 29))
    invoke(6, now=datetime(2027, 7, 1))
    invoke(6, rows=[])
    invoke(6, rows=SAMPLE["rows"][:-1])
    for index, col, value in ((1, "A", "changed"), (3, "A", "weekly"), (4, "J", "wrong"),
                              (5, "L", "3 bedrooms"), (6, "B", "Median"), (8, "Q", "-1"),
                              (8, "P", "?"), (10, "A", "Metro"), (11, "AA", "")):
        rows = deepcopy(SAMPLE["rows"])
        rows[index][col] = value
        invoke(6, rows=rows)
    invoke(4, failure=cli.nzfetch.Blocked("403"))
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))
    assert invoke(4, failure=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    report["checks"].extend(["quarter_age", "split_postcode", "suppression", "columns", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
