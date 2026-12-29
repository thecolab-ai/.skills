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
    with patch.object(cli, "datetime", Clock), patch.object(cli, "fetch_text", return_value=page,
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
    check(6, "--previous", "--on", "2026-12-09")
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
    description = ('<p class="card-text line-break">Note: Closed Monday for a holiday.&#xA;'
                   'Pottery from Te Whare Toi &amp; Crown Lynn.</p>')
    page = future.replace("</h3>", "</h3>" + description, 1)
    data = check(0, "--mentions", "“Crōwn–Lynn”", "--on", "2027-02-01", page=page)
    row, = data["results"]
    assert row["calendar_note"] == "Note: Closed Monday for a holiday." and row["description_match"]
    assert data["meta"]["skipped_count"] == 1 and data["meta"]["skipped"][0]["position"] == 2
    assert data["meta"]["description_filter"] == "“Crōwn–Lynn”"
    check(6, "--mentions", "missing", page=page)
    check(2, "--query", "Crown Lynn", page=page)
    check(2, "--mentions", " ’ ", page=page)
    check(2, "--previous", "--mentions", "estate")
    complete = page.replace("Tuesday, 2 March 2027</h3>", 'Tuesday, 2 March 2027</h3><p class="card-text">Art</p>')
    check(2, "--mentions", "Crown Lynn", "--on", "2027-03-02", page=complete)
    check(2, "--mentions", "Art", "--query", "estate", page=complete)
    assert check(0, page=complete)["results"][1]["calendar_note"] is None
    split = complete.replace("</p>", '</p><p class="card-text"><strong>Gold</strong></p>', 1)
    check(6, "--mentions", "Gold", page=split)
    assert check(0, "--mentions", "Art", page=split)["meta"]["skipped_count"] == 1
    sales = check(0, page=split)["results"]
    assert len(sales) == 2 and sales[0]["calendar_note"] == row["calendar_note"]
    check(6, page=complete.replace("</html>", '<a href="?page=2">2</a></html>'))
    for option, value in (("--query", " "),
                          ("--on", "2026-02-29"), ("--on", "2026-01"), ("--unknown", "x")):
        check(2, "--previous", option, value)
    check(6, "--previous", page='<link rel="alternate next" href="/more">' + PAGE)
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


def check_empty():
    import re
    empty = re.sub(r'(<section class="hover-list">).*?</section>', r'\1</section>', PAGE, flags=re.S)
    check(6, "--previous", page=empty)
    check(6, "--previous", page=PAGE.replace("d-md-flex", "other"))
    check(6, "--previous", "--query", "missing")


def check_redirects():
    url = cli.BASE + "/auctions/upcoming-auctions"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url + "/")
        assert cli.fetch_text(url) == "page"
        fetch.return_value = (b"page", "text/html", cli.BASE + "/auctions/previous-auctions")
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    check_empty()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    print(json.dumps(report))
