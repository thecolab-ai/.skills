#!/usr/bin/env python3
"""Check the mobile offers without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/plans.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke()
    meta = data["meta"]
    assert meta["latest_data"] == "2026-11-02" and meta["gst_included"]
    assert meta["total"] == meta["returned"] == 15 and meta["paging_complete"]
    rows = invoke("--kind", "combo")["results"]
    assert len(rows) == 8 and all(r["auto_renew"] and r["validity"] == "one month" for r in rows)
    assert rows[0]["price_nzd"] == 89 and "301.25MB" in rows[0]["allocation"]
    assert rows[1]["allocation"].endswith("Texts.") and "Unlimited* NZ data." in rows[-1]["allocation"]
    assert not any(r["name"] == "$95 Combo" for r in rows)
    packs = invoke("--kind", "pack")
    assert packs["meta"]["catalogue_total"] == 15 and packs["meta"]["total"] == 7
    assert all(not r["auto_renew"] and r["validity"] == "28 days" for r in packs["results"])
    assert "501.25 MB" in packs["results"][2]["allocation"]
    invoke("--kind", "unknown", expected=2)
    invoke("--page", "2", expected=2)
    for page in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("2026", "2024"), PAGE.replace("2026", "2027"),
                 PAGE.replace("include GST", "exclude GST"), PAGE.replace("Allocation", "Service"),
                 PAGE.replace("$89 Combo", "$99 Combo"), PAGE.replace("28 days", "30 days"),
                 PAGE.replace("and auto-renew.", "and may auto-renew."), PAGE.replace("<tr>", "", 1),
                 PAGE.replace("Retired Combos:", "More:"), PAGE.replace("501.25 MB", "0 MB"),
                 PAGE.replace("Texts ,", ""), PAGE + '<a rel="next">Next</a>'):
        invoke("--kind", "combo", page=page, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
