#!/usr/bin/env python3
"""Exercise the calendar and JSON CLI offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/calendar.html").read_text(encoding="utf-8")


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        assert tz is cli.NZ
        return cls(2026, 12, 23, tzinfo=tz)


def check(code, *args, page=PAGE, error=None):
    with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_text", return_value=page,
                                                          side_effect=error), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    m = check(0, "--previous")["meta"]
    assert m["total"] == 2 and m["partial"] and m["paging_complete"]
    assert m["skipped_count"] == 1 and m["skipped"][0]["position"] == 2
    for day in ("10", "12", "14"):
        row, = check(0, "--previous", "--query", "estate", "--on", "2026-12-" + day)["results"]
        assert row["sale_url"] == cli.BASE + "/auctions/X0039"
        assert (row["first_date"], row["last_date"]) == ("2026-12-10", "2026-12-14")
    future = PAGE.replace("previous-auctions", "upcoming-auctions").replace(
        "Thursday, 10 - Monday, 14 December 2026", "Thursday, 28 January - Monday, 1 February 2027"
    ).replace("December 2025", "Tuesday, 2 March 2027").replace("Live Auction", "Timed &#x2B; Live Auction")
    data = check(0, page=future)
    a, b = data["results"]
    assert not data["meta"]["partial"] and a["first_date"] == "2027-01-28" and a["last_date"] == "2027-02-01"
    assert b["first_date"] == b["last_date"] and b["auction_type"] == "Timed + Live Auction"
    assert b["sale_url"] is None
    for option, value in (("--query", "missing"), ("--query", " "), ("--on", "2026-12-09"),
                          ("--on", "2026-02-29"), ("--on", "2026-01"), ("--unknown", "x")):
        check(2, "--previous", option, value)
    for page in ("", PAGE[:-10], PAGE.replace("card-title", "renamed"), PAGE.replace("Thursday", "Friday"),
                 PAGE.replace('href="/auctions/X', 'href="https://example.invalid/X'),
                 PAGE.replace("</section>", '<a rel="next">Next</a></section>')):
        check(6, "--previous", page=page)
    check(6, page=PAGE.replace("previous-auctions", "upcoming-auctions"))
    check(6, page=PAGE)
    check(4, error=cli.nzfetch.Blocked("403"))
    check(5, error=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
    assert check(4, error=limited)["error"]["retry_after"] == "20"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    print(json.dumps(report))
