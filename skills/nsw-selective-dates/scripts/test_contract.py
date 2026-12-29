#!/usr/bin/env python3
"""Offline checks for test dates, notices, dates, partial rows and errors."""
from datetime import datetime
from unittest import TestCase
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, check, fixture
from contract_test import run_contract_test


def tests():
    check()
    makeup = fixture("--activity", "‘Mākeup–test’")["results"]
    assert [r["dates"] for r in makeup] == [["2027-06-11"], ["2027-06-10"]]
    assert all("Make-up Test" in r["activity"] for r in makeup)
    compact = PAGE.replace("Make-up", "Makeup")
    assert fixture("--entry", "oc", "--activity", "make up test", page=compact)["meta"]["returned"] == 1
    assert fixture("--activity", "Makeu", page=compact)["meta"]["returned"] == 2
    faq = ('<div id="lateapp" class="cmp-text"><h3>Can I submit a late application?</h3>'
           '<p>No late applications will be accepted.</p></div>')
    full = PAGE.replace("</html>", faq + "</html>")
    closing = fixture("--entry", "shs", "--activity", "applications close", page=full)
    assert closing["meta"]["submission_notices"] == fixture()["meta"]["submission_notices"] + [
        "No late applications will be accepted."]
    assert closing["meta"]["total"] == 8 and closing["results"][0]["dates"] == ["2027-02-15"]
    for tag in ("<div id = 'lateapp'", '<div\nid="lateapp"'):
        quoted = full.replace('<div id="lateapp"', tag)
        assert fixture(page=quoted)["meta"]["submission_notices"] == closing["meta"]["submission_notices"]
    for bad in (full.replace("No late", "<del>No</del> late"), full.replace(faq, faq * 2),
                full.replace("No late", "For ENTRY IN 2029 no late"),
                full.replace("</p></div>", "</p><div></div><p>Exceptions apply.</p></div>"),
                full.replace("</html>", '<a rel="nofollow next">more</a></html>'),
                full.replace("No late applications will be accepted.", " "),
                full.replace("No late", "For entry in 2029 no late"), full.replace("Can I submit", "Am I eligible for")):
        assert fixture(page=bad)["error"]["code"] == 6
    for args in (["--activity", ""], ["--entry", "unknown"], ["--activity", "none"],
                 ["--entry", "oc", "--activity", "selective"]):
        assert fixture(*args)["error"]["code"] == 2
    for page in ("", PAGE[:-10], PAGE.replace("</html>", '<a rel="next"></a></html>'),
                 PAGE.replace("22-Dec", "21-Dec"), PAGE.replace("+11:00", "+10:00"),
                 PAGE.replace("2028", "2027", 1), PAGE.replace("Activity", "Deadline", 1),
                 PAGE.replace("<tbody>", '<tbody hidden>', 1), PAGE.replace("Year 7 entry", "Year 8 entry"),
                 PAGE.replace("24 December", "<del>24 December</del>")):
        assert fixture(page=page)["error"]["code"] == 6
    inactive = PAGE.replace("<h3>", '<script type="text/template"><h3>', 1).replace("</table>", "</table></script>", 1)
    assert fixture("--entry", "shs", page=inactive)["error"]["code"] == 6
    assert "Old schedule" in fixture(now=datetime(2027, 6, 12))["meta"]["notice"]
    assert fixture(now=datetime(2026, 12, 21))["error"]["code"] == 6
    for old, new in (("14 May 2027", "31 February 2027"), ("14 May 2027", "13 May 2027"),
                     ("14 May 2027", "14 May 2026"), ("14 May 2027", "<s>14 May 2027</s>"),
                     ("Selective High School Placement Test", "Opportunity Class Placement Test"),
                     ("13 &amp; 14 May 2027", "")):
        bad = fixture(page=PAGE.replace(old, new, 1))
        assert bad["meta"]["partial"] and bad["meta"]["skipped_count"] == 1
        assert bad["meta"]["skipped"][0]["position"] == 3 and len(bad["results"]) == 7
    row = next(line for line in PAGE.splitlines() if "Applications open" in line)
    for replacement in ("<!--" + row + "-->", row.replace("<tr>", '<tr style="display : none;">')):
        assert fixture(page=PAGE.replace(row, replacement, 1))["meta"]["returned"] == 7
    dup = fixture(page=PAGE.replace(row, row + row.replace("5 November", "4 November"), 1))
    assert dup["meta"]["skipped_count"] == 2 and dup["meta"]["returned"] == 7
    expanded = PAGE.replace("</tbody>", "<tr><td>25 June 2027</td><td>Last day to change school choices</td><td><br /></td></tr></tbody>", 1)
    for old, new, position in (("5 November 2026", "5 November 2027", 1),
                               ("25 June 2027", "25 June 2026", 5)):
        altered = expanded.replace(old, new, 1)
        result = fixture(page=altered)
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
        skip, = result["meta"]["skipped"]
        assert skip["entry"] == "shs" and skip["position"] == position and skip["activity"]
        assert fixture("--entry", "oc", page=altered)["meta"]["returned"] == 4
        shs = fixture("--entry", "shs", page=altered)["results"]
        assert len(shs) == 4 and all(r["date_label"] != new for r in shs)
    ambiguous = fixture(page=PAGE.replace("11 June 2027", "11 April 2027"))
    assert [r["position"] for r in ambiguous["meta"]["skipped"]] == [3, 4]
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


def check_empty_listing():
    import re
    empty = re.sub(r"<tbody>.*?</tbody>", "<tbody></tbody>", PAGE, flags=re.S)
    one = re.sub(r"<tbody>.*?</tbody>", "<tbody></tbody>", PAGE, count=1, flags=re.S)
    for bad in (empty, one, PAGE.replace("<tr", "<other"), empty.replace("</tbody>", "unavailable</tbody>"),
                empty.replace("</html>", "<a rel='next'></a></html>")):
        assert fixture("--entry", "shs", page=bad)["error"]["code"] == 6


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
    check_empty_listing()
    tests()
    print("[PASS] NSW application notices, dates, partial rows, dates and transport errors")
    raise SystemExit(run_contract_test(ROOT))
