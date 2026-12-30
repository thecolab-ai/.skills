#!/usr/bin/env python3
"""Offline public-register checks using de-identified markup."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/search.html").read_text(encoding="utf-8")


def query(body=PAGE, keyword="sample", final=None):
    reply = (body.encode(), "text/html", final or cli.REGISTER + "?" + cli.urlencode({"keyword": keyword}))
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 23)):
        return cli.run([keyword, "--json"])


def fixtures():
    assert "seven days" in query(PAGE.replace("2026", "2024"))["meta"]["notice"]
    result = query()
    assert result["meta"]["latest_data"] == "2026-12-22"
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["paging_complete"]
    row, = result["results"]
    assert row["name"] == "Example, Sample" and row["location"] == "Not available"
    assert row["status"] == "Not practising" and row["certificate_expires"] == "2025-11-30"
    associate = PAGE.replace("tag--doctor", "tag--associate").replace("Doctor", "Physician Associate")
    assert query(associate)["results"][0]["profession"] == "Physician Associate"


def hostile():
    start = PAGE.index('<li class="b-search-register-tile ')
    end = PAGE.index("</li>\n</ul>\n<div id=") + len("</li>")
    cards = "".join(PAGE[start:end].replace("/sample/", f"/sample-{i}/") for i in range(20))
    partial = (PAGE[:start].replace("1 practitioner", "21 practitioners") + cards +
               '<a class="b-pagination__loadbutton">More</a>' + PAGE[end:])
    partial = partial.replace("Not practising (certificate expires 30 November 2025)",
                              "Inactive (certificate expires 31 May 2027)", 1)
    result = query(partial)
    assert len(result["results"]) == 20
    info = result["meta"]
    assert info["total"] == 21 and info["returned"] == 20 and not info["paging_complete"]
    assert result["results"][0]["status"] == "Inactive"
    assert result["results"][0]["certificate_expires"] == "2027-05-31"
    assert result["results"][1]["status"] == "Not practising"
    # A card outside the results panel still contradicts the reported total.
    extra = PAGE[start:end].replace("/sample/", "/another/")
    assert query(PAGE.replace("</html>", extra + "</html>"))["error"]["code"] == 6
    for wrong in ("status-history", "statusOld"):
        assert query(PAGE.replace("content-status", "content-" + wrong))["error"]["code"] == 6
    assert query(PAGE.replace("tag--doctor", "tag--associate"))["error"]["code"] == 6
    for target in ("keyword=other&amp;start=21", "keyword=sample&amp;start=42"):
        bad = partial.replace('<a class="b-pagination', f'<a href="{cli.PATH}?{target}" class="b-pagination')
        assert query(bad)["error"]["code"] == 6
    pager = partial.replace('<a class="b-pagination', f'<a href="{cli.PATH}?keyword=sample&amp;start=21" class="b-pagination')
    assert query(pager)["results"] == result["results"]
    wrong_host = pager.replace(f'href="{cli.PATH}?', f'href="https://example.invalid{cli.PATH}?')
    assert query(wrong_host)["error"]["code"] == 6
    for old, new in (("Inactive", "Unknown"), ("31 May", "32 May"), ("Not available", "�"),
                     ("content-status", "missing"), ("Inactive", "<del>Inactive</del>")):
        result = query(partial.replace(old, new, 1))
        meta = result["meta"]
        assert meta["returned"] == 19 and meta["total"] == 21 and meta["partial"] and not meta["paging_complete"]
        assert meta["skipped"] == ["Example, Sample"] and meta["skipped_count"] == 1
        assert "Skipped 1: Example, Sample" in meta["notice"]
        assert result["results"][0]["url"].endswith("/sample-1/")
    assert query(PAGE.replace("search-results-wrap", "missing"))["error"]["code"] == 6
    assert "approximate" in query(PAGE.replace("<mark>Sample</mark>", "Other"))["meta"]["notice"]
    keyword = "Ō’Name–Test"
    page = PAGE.replace('value="sample"', f'value="{keyword}"').replace("&ldquo;sample", "&ldquo;" + keyword)
    page = page.replace("<mark>Sample</mark>", "O'Name-Test")
    result = query(page, keyword)
    assert "approximate" not in result["meta"]["notice"] and not result["meta"]["partial"]
    assert result["results"][0]["name"] == "Example, O'Name-Test"
    assert query(page, "O'Name-Test")["error"]["code"] == 6
    for status in ("Inactive", "Suspended", "Practising", "Not Practising"):
        page = PAGE.replace("Not practising (certificate expires 30 November 2025)", status)
        row, = query(page)["results"]
        assert row["status"] == status and row["certificate_expires"] is None
    for bad in ("", PAGE[:-10], PAGE.replace("2026", "2030"),
                PAGE.replace("</html>", "<!-- </html> -->"),
                PAGE.replace("content-status", "removed"), PAGE.replace("1 practitioner", "2 practitioners"),
                PAGE.replace('value="sample"', 'value=""'), partial.replace("loadbutton", "missing"),
                PAGE.replace("30 November", "32 November"), PAGE.replace("doctor/sample/", "../"), PAGE.replace("Not practising", "Unknown")):
        result = query(bad)
        assert not result["results"] and result["error"]["code"] == 6
    assert query(keyword=" ")["error"]["code"] == 2
    assert query(PAGE.replace('<h3>1 practitioner', '<h3 class="b-results-message__message__title">No results</h3>'))["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            result = cli.run(["sample", "--json"])
            assert result["error"]["code"] == code
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert result["error"]["retry_after"] == "45"


def check_empty():
    empty = (SKILL / "tests/fixtures/empty.html").read_text(encoding="utf-8")
    keyword = "Qzzqxz"
    url = cli.REGISTER + "?keyword=" + keyword
    for flags in (["--json"], []):
        out = io.StringIO()
        reply = (empty.encode(), "text/html", url)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(out):
            assert cli.main([keyword, *flags]) == 0, out.getvalue()[:300]
        text = out.getvalue()
        assert "no practitioners listed" in text.lower(), text[:300]
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"] == url
            assert data["meta"]["total"] == 0 and data["meta"]["paging_complete"]
    for bad in (empty.replace("</html>", '<a href="?keyword=Qzzqxz&amp;start=21">More</a></html>'),
                empty.replace("No results", "Unavailable"), empty.replace("Try using", "Cannot load"),
                empty.replace("&ldquo;Qzzqxz", "&ldquo;other"), empty.replace("</ul>", "<a rel='next'></a></ul>"),
                empty.replace("</html>", "<a rel = 'next'>More</a></html>"),
                empty.replace("<ul ", "<!--<ul ").replace("</ul>", "</ul>-->"),
                empty.replace("<ul ", "<script><ul ").replace("</ul>", "</ul></script>")):
        assert query(bad, keyword)["error"]["code"] == 6
    for final in (cli.REGISTER, cli.ROOT + "/?keyword=" + keyword, url + "&keyword=other",
                  url + "&page=2", url + "x", cli.REGISTER + "?keyword="):
        assert query(empty, keyword, final)["error"]["code"] == 6
    canonical = cli.REGISTER + "?keyword=Qzzqxz%20Two"
    assert query(empty.replace(keyword, keyword + " Two"), keyword + " Two", canonical)["meta"]["total"] == 0
    assert query(PAGE.replace("</html>", '<a href="?page=2">More</a></html>'))["error"]["code"] == 6
    assert query(PAGE.replace("</html>", '<a rel="nofollow next" href="/p/2">More</a></html>'))["error"]["code"] == 6
    assert query(PAGE.replace("</html>", '<a href="?keyword=sample&amp;start=21">More</a></html>'))["error"]["code"] == 6
    assert query(empty, keyword, cli.REGISTER.rstrip("/") + "?keyword=" + keyword)["meta"]["total"] == 0
    assert query(final=cli.REGISTER)["error"]["code"] == 6
    assert query(PAGE.replace("&ldquo;sample", "&ldquo;other"))["error"]["code"] == 6
    assert query(PAGE.replace("b-search-register-tile", "changed"))["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
