#!/usr/bin/env python3
"""Check the marine notices against a trimmed public table."""
import json
import re
from unittest.mock import patch

from smoke_test import BLOCK, ROOT, cli, fixture, fixtures, invoke
from contract_test import audit_skill


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url + "/")):
        assert cli.fetch_text(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url.rsplit("/", 1)[0])):
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "Redirect" in str(exc)
        else:
            raise AssertionError("Redirect to parent page accepted")


def check_notice_queries():
    first = fixture(BLOCK, 0)["results"][:1]
    assert fixture(BLOCK, 0, "--number", "2026/3")["results"] == first
    assert fixture(BLOCK, 0, "--search", "2026/03")["results"] == first
    assert fixture(BLOCK, 0, "--search", "“2026 / 3”", "--listing", "current")["results"] == first
    fixture(BLOCK, 2, "--search", "2026/03", "--number", "2026/02")
    fixture(BLOCK, 2, "--search", "2026/03", "--listing", "recently-cancelled")
    page = BLOCK.replace("Sanctions", "AMSA&rsquo;s &ndash; M&amacr;rine notices")
    row, = fixture(page, 0, "--search", "AMSA's—Marine")["results"]
    assert row["title"] == "AMSA’s – Mārine notices"


def check_row_markup():
    rows = fixture(BLOCK, 0)["results"]
    for variant in (BLOCK.replace("Marine notice", "Marine&nbsp;notice"),
                    BLOCK.replace("<tbody>", "<tbody>&#160;"),
                    BLOCK.replace("<tbody>", "<tbody>&nbsp;<!-- entries -->")):
        assert fixture(variant, 0)["results"] == rows
    empty_row = fixture(BLOCK.replace("<tbody>", "<tbody><tr/>", 1), 0)
    assert empty_row["results"] == rows and empty_row["meta"]["skipped_count"] == 1
    broken = BLOCK.replace("Sanctions", "<em>Sanctions")
    data = fixture(broken, 0)
    assert len(data["results"]) == 7 and data["meta"]["skipped_count"] == 1
    assert data["meta"]["skipped"] == [dict(listing="recently-cancelled", row=1, number="2025/01",
                                            reason="unreadable row markup")]
    fixture(broken, 6, "--number", "2025/01")
    # A damaged cancellation still contradicts a current listing of the same number.
    clash = broken.replace("2025/01", "2026/03")
    assert fixture(clash, 0)["meta"]["skipped_count"] == 2
    fixture(clash, 6, "--number", "2026/03")
    for cell in ("<strong>2026/03</strong>", "&nbsp;2026/03", "2026&#47;03"):
        page = broken.replace("2025/01", cell)
        assert fixture(page, 6, "--number", "2026/03")["meta"]["skipped_count"] == 2
    fixture(BLOCK.replace("</tr>\n<tr>", "\n<tr>", 1), 6)
    fixture(BLOCK.replace("</tbody>", "unparsed text</tbody>", 1), 6)


if __name__ == "__main__":
    check_redirects()
    check_notice_queries()
    check_row_markup()
    blank = re.sub(r"<tbody>.*?</tbody>", "<tbody></tbody>", BLOCK, count=1, flags=re.S)
    fixture(blank, 6, "--listing", "current")
    fixture(blank, 6)
    page = re.sub(r"<tbody>.*?</tbody>", "<tbody></tbody>", BLOCK, flags=re.S)
    fixture(page, 6)
    fixture(page.replace("<tbody>", "<tbody>Blocked"), 6)
    report = audit_skill(ROOT)
    fixtures()
    for field, page in (
        ("pdf_url", re.sub(r'<td><a href="/sites/.*?</a></td>', "<td></td>", BLOCK, count=1)),
        ("html_url", re.sub(r'<td><a href="/about/.*?</a></td>', "<td> </td>", BLOCK, count=1)),
        ("pdf_url", BLOCK.replace("/sites/", "//example.org/", 1)),
        ("pdf_url", BLOCK.replace(".pdf", ".htm", 1)),
        ("html_url", BLOCK.replace(">HTML<", ">PDF<", 1)),
        ("category", BLOCK.replace("Occupational health and safety", "&nbsp;", 1)),
    ):
        intact = fixture(page, 0, "--number", "2013/09")
        assert intact["results"][0]["number"] == "2013/09"
        full = fixture(page, 0)
        assert len(full["results"]) == 8 and full["results"][0][field] is None
        empty = fixture(page, 6 if field == "category" else 2, "--search", "Nonexistent")
        assert "partial" in empty["error"]["message"].lower()
        for data in (intact, full, empty):
            meta = data["meta"]
            assert meta["partial"] and meta["incomplete_count"] == 1
            assert meta["incomplete"] == [{"number": "2026/03", "unknown_fields": [field]}]
    assert not fixture(BLOCK, 0)["meta"]["partial"]
    for page, section, number in (
        (BLOCK.replace("Sanctions", ""), "recently-cancelled", "2025/01"),
        (BLOCK.replace("Reporting onboard MLC complaints to AMSA - Cruise vessels", ""), "current", "2026/03"),
        (BLOCK.replace("2026/03", "2026/003"), "current", None),
    ):
        full = fixture(page, 0)
        assert len(full["results"]) == 7
        assert fixture(page, 0, "--number", "2013/09")["results"][0]["number"] == "2013/09"
        empty = fixture(page, 6, "--search", "Nonexistent")
        for data in (full, empty):
            meta = data["meta"]
            assert meta["partial"] and meta["skipped_count"] == 1
            assert meta["listing_counts"][section] == 4 and meta["total_notices"] == 8
            expected = dict(listing=section, row=1, number=number)
            if number is None:
                expected["title"] = "Reporting onboard MLC complaints to AMSA - Cruise vessels"
            assert meta["skipped"] == [expected]
    first = re.search(r"<tr><td>2026/03.*?</tr>", BLOCK)[0]
    repeated = BLOCK.replace(first, first * 3)
    result = fixture(repeated, 0, "--number", "2026/03")
    assert len(result["results"]) == 1
    assert result["meta"]["skipped"] == [
        dict(listing="current", row=i, number="2026/03", reason="duplicate") for i in (2, 3)]
    assert result["meta"]["total_notices"] == 10 and result["meta"]["partial"]
    for page, number, reason, skipped in (
        (BLOCK.replace("2026/03", "2206/03"), "2206/03", "year after index date", 1),
        (BLOCK.replace("2025/01", "2026/01"), "2026/01", "conflicting entries", 2),
        (BLOCK.replace("2026/02", "2026/03"), "2026/03", "conflicting entries", 2),
        (BLOCK.replace("<td>Sanctions</td>", ""), "2025/01", "unexpected cells", 1),
    ):
        full = fixture(page, 0)
        meta = full["meta"]
        assert meta["partial"] and meta["skipped_count"] == skipped
        assert meta["listing_counts"] == {"current": 4, "recently-cancelled": 4}
        assert len(full["results"]) == 8 - skipped
        assert all(r["number"] == number and r["reason"] == reason for r in meta["skipped"])
        assert fixture(page, 0, "--number", "2013/09")["results"][0]["number"] == "2013/09"
        fixture(page, 6, "--number", number)
    assert fixture(BLOCK.replace("1 December 2026", "1 December 2025"), 0)["meta"]["skipped_count"] == 3
    for changed in ("", BLOCK[:-10], BLOCK.replace("Title", "Name"),
                    BLOCK.replace("1 December", "31 December"), BLOCK.replace("Recently cancelled", "Other"),
                    BLOCK + "<link rel = 'next'>", BLOCK + '<a rel="next">Next</a>'):
        fixture(changed, 6)
    for args in (("--invalid",), ("--search", "  "), ("--search", "Nonexistent"),
                 ("--number", "2026-1"), ("--number", "2026/99"), ("--listing", "all"),
                 ("--listing", "current", "--number", "2025/01")):
        fixture(BLOCK, 2, *args)
    for failure, expected in ((cli.nzfetch.FetchError("timeout"), 5),
                              (cli.nzfetch.Blocked("403"), 4),
                              (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        with patch.object(cli, "fetch_text", side_effect=failure):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == failure.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
