#!/usr/bin/env python3
"""Exercise the monthly summary CLI without network calls."""
import io
import json
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, TODAY, check_fixture
from contract_test import audit_skill


def invoke(data, code, *args, today=TODAY):
    out = io.StringIO()
    with patch.object(cli, "local_date", return_value=today), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_json", side_effect=[data]):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["source_url"] == cli.SOURCE_URL and payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    return payload


def check_cli():
    data = json.loads(SAMPLE.read_text(encoding="utf-8"))
    results = invoke(data, 0)
    assert results["meta"]["paging_complete"] and results["meta"]["returned"] == 6
    assert results["meta"]["latest_data"] == "2026-12"
    assert [row["trade_count"] for row in results["results"]] == [63, 155, 169, 122, 149, 95]
    november = invoke(data, 0, "--month", "2026-11")["results"]
    assert len(november) == 1 and not november[0]["partial"] and november[0]["volume_ml"] == 205303
    previous = [dict(row, yy="25") for row in data]
    assert invoke(data + previous, 0, "--month", "2025-11")["results"][0]["month"] == "2025-11"
    assert cli.water_year(date(2027, 6, 30)) == 2026 and cli.water_year(date(2027, 7, 1)) == 2027
    for month in ("", "garbage", "2026-13", "2027-01", "2010-10"):
        invoke(data, 2, "--month", month)
    invoke(data, 2, "--page", "2")
    for bad in ([], {}, previous, data[:-1], data + data[:1], [dict(row, Aug=None) for row in data],
                [dict(row, Title="Other") for row in data], [dict(row, Jan="1") for row in data],
                [dict(row, Total="0") for row in data], [dict(row, Jul="-1") for row in data]):
        invoke(bad, 6)
    missing = invoke(data, 0, today=date(2027, 1, 3))
    assert missing["results"][-1]["trade_count"] is None
    assert missing["results"][-1]["median_aud_per_ml"] is None
    invoke(data, 6, "--month", "2027-01", today=date(2027, 1, 3))
    invoke(data, 6, today=date(2027, 2, 1))
    invoke(cli.nzfetch.Blocked("blocked"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    check_cli()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
