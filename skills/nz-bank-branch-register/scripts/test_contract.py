#!/usr/bin/env python3
"""Exercise the register edition, CSV and local pagination offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
PAGE = (FIX / "edition.html").read_text(encoding="utf-8")
BODY = (FIX / "branches.csv").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, body=BODY):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[page, body]) as fetch:
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    assert [c.args[0] for c in fetch.call_args_list] == [cli.SOURCE_URL, cli.CSV_URL][:fetch.call_count]
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data, fetch.call_count


def check_fixture():
    data, count = invoke("09-0001")
    assert count == 2 and data["meta"]["latest_data"] == "2026-12-18"
    assert data["results"] == invoke("090001")[0]["results"]
    row, = data["results"]
    assert row["branch_number"] == "0001" and row["physical_address"] == ["Level 1, Example Road"]
    assert row["bank_number"] == "09" and row["latest_status"] == "A"
    with patch.object(cli, "PAGE_SIZE", 2):
        first, _ = invoke("09")
        assert first["meta"]["next_page"] == 2 and first["meta"]["total"] == 3
        last, _ = invoke("09", "--page", "2")
        assert last["meta"]["paging_complete"] and last["meta"]["next_page"] is None
        assert last["results"][0]["city"] is None and last["results"][0]["national_clearing_code"] == "090013"
        invoke("09", "--page", "3", expected=2)
    for args in (["9"], ["09-0001-extra"], ["09", "--page", "0"], ["09", "private"]):
        error, count = invoke(*args, expected=2)
        assert count == 0 and "private" not in str(error)
    invoke("08", expected=2)
    for page in ("", PAGE[:-15], PAGE + PAGE, PAGE.replace("2026", "2024"), PAGE.replace("2026", "2027"),
                 PAGE.replace("18 Dec ", "12 Dec "), PAGE.replace("csv/", "txt/")):
        invoke("09", page=page, expected=6)
    for body in ("", BODY.splitlines()[0] + "\n", BODY[:-1], BODY.replace("090013", "090001"),
                 BODY.replace("City", "State"), BODY.replace("0013,090013", "0012,090012"),
                 BODY.replace("Test Bank", ""), BODY.replace(",,A", ",A")):
        invoke("090001", body=body, expected=6)
    invoke("09", page=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("09", body=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke("09", body=limited, expected=4)[0]["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
