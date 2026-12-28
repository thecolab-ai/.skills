#!/usr/bin/env python3
"""Check filtered ACT payments and missing fields using a trimmed public response."""
import json
from datetime import datetime
from pathlib import Path
import sys
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ["--contract", "ritm2605667"]


def fixtures():
    view, count, rows = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())

    def run(args=CONTRACT, meta=view, total=count, page=rows, now=datetime(2026, 12, 23)):
        with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.time, "sleep"), \
                patch.object(cli.nzfetch, "fetch_json", side_effect=[meta, total, page]) as fetch:
            clock.now.return_value = now
            result = cli.run([*args, "--limit", "3", "--json"])
            if fetch.call_count == 3:
                urls = [call.args[0] for call in fetch.call_args_list]
                assert urls[0] == cli.VIEW
                params = [parse_qs(urlsplit(url).query) for url in urls[1:]]
                assert params[0]["$where"] == params[1]["$where"]
                assert params[1]["$order"] == ["payment_date DESC,:id"]
                assert params[1]["$offset"] == [str(result.get("meta", {}).get("offset", 0))]
            return result

    data = run()
    info = data["meta"]
    one, two, three = data["results"]
    assert info["next_offset"] == 3 and not info["paging_finished"] and info["total"] == 20
    assert info["latest_data"] == "2026-11-30" and "October 2026" in info["catalogue_coverage"]
    assert one["payment_amount"] == "78210.63" and one["date_invoice_received"] == "2026-11-09"
    assert not one["supplier_repeats_description"] and two["supplier_repeats_description"]
    assert three["payment_date"] == "2026-10-06"
    print("[PASS] fixture payment dates, amounts, conflicting coverage label and supplier caveat")

    last = run([*CONTRACT, "--offset", "18"], page=rows[1:])
    assert last["meta"]["paging_finished"] and last["meta"]["next_offset"] is None
    assert len(run(["--abn", "64086174781"])["results"]) == 3
    assert run(["--supplier", "TELSTRA"], total=[{"total": "1"}], page=rows[:1])["results"] == [one]
    missing = {**rows[1], "payment_amount": None}
    missing.pop("date_invoice_received")
    altered = run(page=[{**rows[0], "payment_amount": "-125.50"}, missing, rows[2]])["results"]
    assert altered[0]["payment_amount"] == "-125.50"
    assert altered[1]["date_invoice_received"] is None and altered[1]["payment_amount"] is None
    print("[PASS] fixture last page, name and ABN filters, negative and missing amounts")

    for args in (["--supplier", "%"], ["--unknown"], ["--abn", "1234"], [*CONTRACT, "--offset", "20"]):
        assert run(args)["error"]["code"] == 2
    zero = [{"total": "0"}]
    result = run(total=zero, page=[])
    assert result["results"] == [] and "Spending unknown" in result["meta"]["warning"]
    bare = json.loads(json.dumps(view))
    column, = (c for c in bare["columns"] if c["fieldName"] == "payment_date")
    column["cachedContents"] = {"non_null": "0", "null": "0"}
    nothing = run(meta=bare, total=zero, page=[])
    assert nothing["results"] == [] and "error" not in nothing and nothing["meta"]["latest_data"] is None
    assert run(meta=bare)["error"]["code"] == 6
    for unusable in ({}, None, {"non_null": False, "null": "0"}):
        column["cachedContents"] = unusable
        assert run(meta=bare, total=zero, page=[])["error"]["code"] == 6
    from contract_test import assert_empty_text
    with patch.object(cli, "run", return_value=result):
        assert_empty_text(cli.main, CONTRACT, "Spending unknown")
    assert run([*CONTRACT, "--offset", "1"], total=zero)["error"]["code"] == 2
    assert run(total=zero)["error"]["code"] == 6
    for page in ([], rows[:2], [rows[0]] * 3, [{**rows[0], "payment_date": "bad"}, *rows[1:]],
                 [{**rows[0], "payment_amount": "NaN"}, *rows[1:]]):
        assert run(page=page)["error"]["code"] == 6
    assert run(["--contract", "other"])["error"]["code"] == 6
    assert run(meta={**view, "columns": view["columns"][:-1]})["error"]["code"] == 6
    assert run(now=datetime(2027, 1, 21))["results"]
    assert "behind monthly" in run(now=datetime(2027, 1, 22))["meta"]["warning"]
    assert run(now=datetime(2025, 1, 1))["error"]["code"] == 6
    print("[PASS] fixture unknown, stale, future, malformed, truncated and duplicate responses")

    assert run(meta=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run(page=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = run(total=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "20"
    print("[PASS] fixture blocked metadata, timeout and retry delay")


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
