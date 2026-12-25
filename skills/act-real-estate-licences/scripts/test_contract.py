#!/usr/bin/env python3
"""Offline register checks with malformed, stale, repeated and missing records."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures

NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)
COLUMNS = cli.FIELDS + ["organisation_type", "licence_class"]


def view(register):
    key, label = cli.REGISTERS[register]
    return dict(id=key, name=label, licenseId="CC_40_BY", attribution="Access Canberra",
                columns=[dict(fieldName=c, dataTypeName="text") for c in COLUMNS],
                rowsUpdatedAt=int(NOW.timestamp()) - 15000)


def invoke(code, rows=SAMPLE[:1], total="1", info=None, args=("18400161",)):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli.time, "sleep"), patch.object(cli.nzfetch, "fetch_json",
            side_effect=[info or view("agent"), [{"total": total}], rows]) as remote:
        clock.now.return_value = NOW
        assert cli.main([*args, "--json"]) == code, out.getvalue()[:300]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        query = remote.call_args.args[0]
        assert "18400161" in query and "name" not in query and "email" not in query
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    assert invoke(0)["results"][0]["licence_class"] is None
    row = {k: SAMPLE[0][k] for k in cli.FIELDS}
    data = invoke(0, [row, row], "2", view("assistant"), ("18400161", "--register", "assistant"))
    assert len(data["results"]) == 2 and "licence_class" not in data["results"][0]
    for date in ("", "01/07/222", "01/072025", "31/02/2025", "01/01/2029"):
        assert invoke(0, [dict(SAMPLE[0], date_of_issue=date)])["results"][0]["issue_date"] is None
    assert "Registration unknown" in invoke(0, rows=[], total="0")["meta"]["warning"]
    invoke(6, total="0")
    invoke(2, args=("12345",))
    invoke(2, args=("18400161", "--register", "sales"))
    invoke(6, total="2")
    invoke(6, rows=[SAMPLE[0]] * 100, total="100")
    invoke(6, rows=[])
    invoke(6, rows=SAMPLE[1:])
    assert "days old" in invoke(0, info=dict(view("agent"), rowsUpdatedAt=1797000000))["meta"]["warning"]
    invoke(6, info=dict(view("agent"), columns=[]))
    invoke(6, info=view("assistant"))
    invoke(4, info=cli.nzfetch.Blocked("403"))
    invoke(5, rows=cli.nzfetch.FetchError("timeout"))
    assert invoke(4, rows=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    report["checks"].extend(["registers", "counts", "dates", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
