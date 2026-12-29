#!/usr/bin/env python3
"""Offline schema, dates, partial directory and error tests."""
from contextlib import redirect_stdout
from datetime import datetime
import io
from unittest import TestCase
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, check, fixture
from contract_test import run_contract_test


def tests():
    check()
    for query, label in (("Dubbo West Public School", "Dubbo West"),
                         ("Ānnandale pre-school", "Annandale"),
                         ("Annandale public preschool", "Annandale"),
                         ("Casino preschool", "Casino (Djanangmum Preschool)")):
        assert [r["name"] for r in fixture("--name", query)["results"]] == [label]
    for query in ("Dubbo public school", "West preschool", "Broken Hill School of the Air public school"):
        assert fixture("--name", query)["error"]["code"] == 2
    assert fixture("--name", "Dubbo West Public School", "--group", "other")["error"]["code"] == 2
    link = "/teaching-and-learning/curriculum/early-learning/public-preschools/enrolment"
    card = f'<a href="{link}"><h4>Enrolment in a public preschool</h4></a>'
    marker = '<h2 class="show-on-sr">'
    linked = PAGE.replace(marker, card + marker)
    assert fixture(page=linked)["meta"]["enrolment_url"] == "https://education.nsw.gov.au" + link
    with patch.object(cli, "lookup", return_value=fixture(page=linked)), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "https://education.nsw.gov.au" + link in out.getvalue()
    assert not fixture()["meta"].get("enrolment_url")
    assert not fixture(page=linked.replace(card, f"<!--{card}-->"))["meta"].get("enrolment_url")
    for inactive in (f'<span href="{link}">Enrolment</span>', card.replace('href=', 'data-href=')):
        assert "enrolment_url" not in fixture(page=linked.replace(card, inactive))["meta"]
    assert fixture("--name", "Alma", page=PAGE.replace("href=", "data-href=", 1))["error"]["code"] == 6
    inactive = PAGE.replace(f'href="{cli.DISTANCE}"', f'data-href="{cli.DISTANCE}"')
    assert fixture(page=inactive)["error"]["code"] == 6
    for args in (["--name", ""], ["--group", "unknown"], ["--name", "none"], ["--name", "Dubbo", "--group", "other"]):
        assert fixture(*args)["error"]["code"] == 2
    for page in ("", PAGE[:-10], PAGE.replace("</html>", '<a rel="next"></a></html>'),
                 PAGE.replace("14-Dec", "13-Dec"), PAGE.replace("Other public", "Other"),
                 PAGE.replace("<ul>", "", 1), PAGE.replace(cli.DISTANCE, "/wrong")):
        assert fixture(page=page)["error"]["code"] == 6
    assert "400 days" in fixture(now=datetime(2028, 1, 25))["meta"]["notice"]
    assert fixture(now=datetime(2026, 12, 13))["error"]["code"] == 6
    for old, new in (("alma-p.", "invalid/"), ("Alma (Alma Bugdlie Preschool)", ""),
                     ("href", "link"), ("Alma (", "<del>Alma</del> (")):
        bad = fixture(page=PAGE.replace(old, new, 1))
        assert bad["meta"]["partial"] and bad["meta"]["skipped_count"] == 1
        assert bad["meta"]["skipped"][0]["position"] == 1 and len(bad["results"]) == 10
    assert fixture(page=PAGE.replace("<li>", '<li class="item">'))["meta"]["returned"] == 11
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "read_page", side_effect=exc):
            data = cli.lookup(["--json"])
        assert data["error"]["code"] == code and data["results"] == []
        if exc.retry_after:
            assert data["error"]["retry_after"] == "20"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    import re
    empty = re.sub(r"<li>.*?</li>", "", PAGE, flags=re.S)
    assert fixture(page=empty)["error"]["code"] == 6
    assert fixture("--name", "missing", page=PAGE.replace("alma-p.", "invalid/", 1))["error"]["code"] == 6
    hidden = PAGE.replace("<li>", "<!--<li>", 1).replace("</li>", "</li>-->", 1)
    assert fixture("--name", "Ālma", page=hidden)["error"]["code"] == 2
    damaged = PAGE.replace("alma-p.", "invalid/", 1)
    assert fixture("--name", "missing", "--group", "distance", page=damaged)["error"]["code"] == 2
    mixed = re.sub(r"(<ul>).*?(</ul>)", r"\1\2", PAGE, count=1, flags=re.S)
    assert fixture("--group", "designated", page=mixed)["error"]["code"] == 6


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url.rstrip("/") + "/#top")
        assert cli.read_page(url) == "page"
        fetch.return_value = (b"page", "text/html", url + "/other")
        with TestCase().assertRaisesRegex(ValueError, "redirect"):
            cli.read_page(url)


if __name__ == "__main__":
    check_redirects()
    check_empty()
    tests()
    print("[PASS] partial directory, link and heading changes, dates and transport errors")
    raise SystemExit(run_contract_test(ROOT))
