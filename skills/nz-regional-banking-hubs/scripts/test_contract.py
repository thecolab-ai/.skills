#!/usr/bin/env python3
"""Check the banking hubs without network access."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/hubs.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None):
    out = io.StringIO()
    with redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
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
    assert meta["latest_data"] is None and meta["timezone"] == "Pacific/Auckland"
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 7
    rows = data["results"]
    assert "public holidays" in rows[0]["hub_hours"] and rows[0]["asb_banker_day"] is None
    assert "24/7" in rows[3]["atm_access"] and rows[4]["atm_access"] is None
    assert rows[-1]["kind"] == "ATM" and rows[-1]["hub_hours"] is None
    one = invoke("--town", "ora")
    assert one["meta"]["returned"] == 1 and one["results"] == [rows[1]]
    assert rows[1]["town"] == "Ōrā" and rows[1]["asb_banker_day"] == "Monday."
    assert "11am" in rows[1]["hub_hours"] and "8am" in rows[1]["atm_access"]
    invoke("--town", "unknown", expected=2)
    invoke("--town", "", expected=2)
    invoke("--page", "2", expected=2)
    changed = PAGE.replace("ASB Banker Day", "ASB Banker Visit", 1)
    assert invoke("--town", "Seventh", page=changed)["warnings"]
    assert invoke("--town", "ora", page=changed)["results"][0]["asb_banker_day"] is None
    less = PAGE.replace("Smart ATM lobby is open 7 days from 8am to 8pm.<br>", "", 1)
    assert invoke("--town", "ora", page=less)["results"][0]["atm_access"] is None
    for page in (PAGE.replace("Opening hours", "Hours"), PAGE.replace("11am", "25am"),
                 PAGE.replace("Phone", ""), PAGE.replace("24/7", ""),
                 PAGE.replace("7 Example Lane,&nbsp;Seventh.", "")):
        assert invoke(page=page)["warnings"]
    for page in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("First", "Third"),
                 PAGE.replace("advance.", "later."), PAGE.replace("Location:", ""),
                 PAGE + '<a rel="next">Next</a>',
                 PAGE.replace("</html>", "<a class='next' href='?page=2'>More</a></html>")):
        invoke("--town", "ora", page=page, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
