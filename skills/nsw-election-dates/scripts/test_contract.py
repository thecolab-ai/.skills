#!/usr/bin/env python3
"""Offline repository and NSW election timeline contracts."""
from unittest import TestCase
from datetime import date
from unittest.mock import patch
import json
import sys
from pathlib import Path

import cli
from smoke_test import PAGE, fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_redirects():
    url = cli.PAGE
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url.rstrip("/") + "/#top")
        assert cli.read_page(url) == "page"
        fetch.return_value = (b"page", "text/html", url + "/other")
        with TestCase().assertRaisesRegex(ValueError, "redirect"):
            cli.read_page(url)


def check_paging():
    page = PAGE.replace("</html>", '<a href="?page=2" rel = "nofollow next">More</a></html>')
    with patch.object(cli, "read_page", return_value=page):
        assert cli.lookup(["--contains", "2027-03-13"])["error"]["code"] == 6


def check_dates():
    def search(term, page=PAGE):
        with patch.object(cli, "read_page", return_value=page):
            return cli.lookup(["--contains", term], today=date(2026, 12, 23))

    for term in ("13 March 2027", "“13 Mārch”", "2027–03–13"):
        row, = search(term)["results"]
        assert row["date"] == "2027-03-13" and len(row["events"]) == 6
    assert search("3 March")["error"]["code"] == 2
    broken = PAGE.replace("8am – ", "")
    data = search("March", broken)
    assert [r["date"] for r in data["results"]] == ["2027-03-08", "2027-03-25"]
    assert data["meta"]["skipped"][0]["label"] == "Saturday, 13 March 2027"
    assert search("13 March", broken)["error"]["code"] == 6
    missing = PAGE.replace('<h4 class="timeline-list-event-heading">Saturday, 13 March 2027</h4>', "")
    assert search("postal", missing)["meta"]["skipped_count"] == 1


if __name__ == "__main__":
    check_paging()
    check_dates()
    check_redirects()
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    empty = PAGE[:PAGE.index("<li ")] + PAGE[PAGE.index("</ol>"):]
    for bad in (empty, empty.replace("</ol>", "Unable to load</ol>"), PAGE.replace("timeline-list-event", "other")):
        with patch.object(cli, "read_page", return_value=bad):
            assert cli.lookup([])["error"]["code"] == 6
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
