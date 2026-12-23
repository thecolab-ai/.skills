#!/usr/bin/env python3
"""Check the DCS register without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/takers.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure) as fetch:
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
        if fetch.called:
            assert fetch.call_count == 1 and fetch.call_args.args[0] == cli.SOURCE_URL
            assert fetch.call_args.kwargs["headers"] == {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-dcs-deposit-takers"}
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke()
    meta = data["meta"]
    assert meta["latest_data"] == "2026-11-03" and meta["paging_complete"]
    assert meta["total"] == meta["returned"] == 3 and "unknown" in meta["note"]
    bnz, finance, revolut = data["results"]
    assert bnz["https"] and bnz["name"] == "Bank of New Zealand"
    assert finance["provider_url"].endswith("?Action=View&Section_id=30")
    assert not revolut["https"] and revolut["provider_url"].startswith("http://")
    assert invoke("--name", " bnz ")["results"] == [bnz]
    assert invoke("--name", "new zealand")["results"] == [bnz, revolut]
    for term in ("", "website", "unknown", "?"):
        invoke("--name", term, expected=2)
    invoke("--page", "2", expected=2)
    for page in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("2026", "2024"), PAGE.replace("2026", "2027"),
                 PAGE.replace("03 November", "04 November"), PAGE.replace("DCS covered", "Other"),
                 PAGE.replace("Finance Direct Limited", "Bank of New Zealand"),
                 PAGE.replace("http://", "ftp://"), PAGE.replace("BNZ website", ""),
                 PAGE.replace("href=", "title="), PAGE.replace("</tbody>", "<tr></tr></tbody>"),
                 PAGE.replace("Not all deposits", "All deposits"), PAGE + '<a rel="next">Next</a>'):
        invoke("--name", "BNZ", page=page, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
