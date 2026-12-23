#!/usr/bin/env python3
"""Check loan columns, group boundaries and multi-rate fees offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
PAGE = (FIXTURES / "fees.html").read_text()


def run(*args, expected=0, page=PAGE, failure=None, now=datetime(2026, 12, 24)):
    with patch.object(cli.nztime, "now", return_value=now), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    data = run()
    meta = data["meta"]
    assert meta["returned"] == meta["total"] == 6 and meta["paging_complete"] and not meta["partial"]
    assert meta["latest_data"] == "2026-07" and meta["currency"] == "NZD"
    adult, junior = run("--search", "dvd")["results"]
    assert adult["group"] == "Adults" and adult["loan_period"] == "28 days" and adult["daily_overdue_fee"] == "50c per day"
    assert junior["group"].startswith("Children") and junior["loan_period"] == "7 days" and junior["daily_overdue_fee"] == "n/a"
    assert run("--search", "holds")["results"][0]["charge"] == "$1.50 (upon collection of item)"
    room, = run("--search", "MEETING ROOMS")["results"]
    assert room["charge"] == "Non-profit organisation: $15 per hour. Commercial organisation: $57 per hour."
    assert run("--search", "interloan")["results"][0]["charge"] == "Price on request"
    assert run("--search", "membership")["results"][0]["charge"] == "$49 per 6 months $98 per 12 months"
    for args in (("--search", " "), ("--search", "nothing"), ("--page", "2")):
        run(*args, expected=2)
    for page in ("", PAGE[:-8], PAGE.replace("<tr>", "", 1), PAGE + '<a rel="next">',
                 PAGE.replace("Daily Overdue Fee", "Total fine"), PAGE.replace("2026", "2027"),
                 PAGE.replace("Children and Young Adults", ""), PAGE.replace("</table>", "</table>Extra terms")):
        run(page=page, expected=6)
    run(now=datetime(2027, 7, 1), expected=6)
    for old, new in (("$57", ""), ("$15", "<del>$15</del>"), ("$98 per 12 months", ""),
                     ("<td>7 days</td>", ""), ("50c per day", "50c"), ("$1.50", "$1."), ("Example Room", "")):
        broken = run(page=PAGE.replace(old, new))
        m = broken["meta"]
        assert m["returned"] == 5 and m["partial"] and m["skipped_count"] == 1 and m["skipped"]
    run("--search", "room", page=PAGE.replace("$57", ""), expected=6)
    duplicate = run(page=PAGE.replace("Interloans - Urgent", "Reservations (Holds) - Adult collections"))
    assert duplicate["meta"]["skipped_count"] == 2
    run(failure=cli.nzfetch.Blocked("403"), expected=4)
    run(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = run(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="40"), expected=4)
    assert limited["error"]["retry_after"] == "40"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
