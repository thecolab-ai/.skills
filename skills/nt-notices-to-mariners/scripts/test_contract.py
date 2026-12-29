#!/usr/bin/env python3
"""Check notice selection, incomplete tables, dates, URLs and network errors."""
from contextlib import redirect_stdout
import io
import json
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import PAGE, SKILL, fixture


def invoke(*args, page=PAGE, failure=None, code=0):
    with patch.object(cli, "fetch_page", return_value=page, side_effect=failure), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    assert invoke("--find", "2026-101")["meta"]["matched_notices"] == 1
    assert invoke("--find", "relocation", page=PAGE.replace("Example", "Re-Location"))["results"]
    invoke("--find", "-", code=2)
    data = invoke("--section", "coastal", "--find", "BAY")
    assert data["meta"]["matched_notices"] == 1 and data["meta"]["total_notices"] == 2
    assert data["meta"]["latest_data"] == "2026-12-01" and data["meta"]["paging_complete"]
    assert data["results"][0]["published"] == "2025-01-02" and "unknown" in data["meta"]["note"]
    assert invoke("--find", "101")["results"][0]["section"] == "local"
    for broken in (PAGE.replace('data-order="20261201"', ''), PAGE.replace("01 Dec 2026", ""),
                   PAGE.replace("2026", "2099"), PAGE.replace("Temporary", "Unclear"),
                   PAGE.replace("20261201", "20261202")):
        part = invoke("--section", "coastal", page=broken)
        assert part["results"] == data["results"] and part["meta"]["partial"]
        assert part["meta"]["skipped_count"] == 1 and "101" in part["meta"]["warning"]
        assert "101" in invoke("--section", "local", page=broken, code=6)["error"]["message"]
    invoke("--find", "missing", code=2)
    invoke("--section", "other", code=2)
    invoke("--find", " ", code=2)
    for page in ("", PAGE[:-20], PAGE.replace("</html>", '<a rel="nofollow NEXT" href="?page=2">More</a></html>'),
                 PAGE.replace("</body>", '<script>{"serverSide":true}</script></body>'),
                 PAGE.replace("coastal", "new"), PAGE.replace("Notice type", "State"),
                 PAGE.replace("data-order=", "missing="),
                 PAGE.replace("nt.gov.au", "example.org"),
                 PAGE.replace(".pdf", ".htm"), PAGE.replace("</tr>", "", 1),
                 PAGE.replace("</body>", "serverSide: true</body>")):
        invoke(page=page, code=6)
    invoke(failure=cli.nzfetch.Blocked("403"), code=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="15"), code=4)
    assert limited["error"]["retry_after"] == "15"


def check_empty():
    import re
    empty = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", PAGE, flags=re.S)
    invoke(page=empty.replace("<table", "<p>Unable to load notices</p><table", 1), code=6)
    invoke(page=empty.replace("<tbody>", "Unavailable<tbody>"), code=6)
    for flags in (["--json"], []):
        with patch.object(cli, "fetch_page", return_value=empty), redirect_stdout(io.StringIO()) as out:
            status = cli.main(flags)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    one = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", PAGE, count=1, flags=re.S)
    data = invoke(page=one)
    assert len(data["results"]) == 1 and "None listed for local" in data["meta"]["note"]
    invoke(page=PAGE.replace("<tr>", "<div>"), code=6)
    assert invoke("--section", "coastal", page=one)["results"] == data["results"]
    assert invoke("--section", "local", page=one)["results"] == []
    invoke(page=one.replace("<tbody>", "<tbody>Error", 1), code=6)
    invoke(page=one.replace("<thead>", "Maintenance<thead>", 1), code=6)


def check_redirects():
    url = cli.SOURCE
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url + "/")):
        assert cli.fetch_page(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url.rsplit("/", 1)[0])):
        with TestCase().assertRaises(ValueError):
            cli.fetch_page(url)


def check_answers():
    assert invoke("--find", "2024–99")["results"] == invoke("--find", "099")["results"]
    page = PAGE.replace("2026 - 101", "2026 - 25")
    assert len(invoke("--find", "25", page=page)["results"]) == 1
    assert invoke("--find", "Local NtM 2026-025", page=page)["results"][0]["section"] == "local"
    invoke("--find", "25", code=2)
    invoke("--find", "#25", code=2)
    assert invoke("--section", "Lōcal", "--find", "101")["results"]
    duplicate = PAGE.split("<tbody>", 1)[1].split("</tbody>", 1)[0].replace("101", "102")
    data = invoke(page=PAGE.replace("</tbody>", duplicate + "</tbody>", 1))
    assert data["meta"]["skipped_count"] == 2 and len(data["results"]) == 1
    assert "101" in data["meta"]["warning"] and "102" in data["meta"]["warning"]
    for broken in (duplicate.replace("Temporary", "Unknown"), duplicate.replace("<td>Temporary</td>", "")):
        data = invoke(page=PAGE.replace("</tbody>", broken + "</tbody>", 1))
        assert data["meta"]["skipped_count"] == 2 and len(data["results"]) == 1
        invoke("--find", "101", page=PAGE.replace("</tbody>", broken + "</tbody>", 1), code=6)
    for bad in (PAGE.replace("<a href=", '<a href="other" data-href=', 1),
                PAGE.replace("<a href=", "<a data-href=", 1),
                PAGE.replace("</tr></tbody>", "Withdrawn</tr></tbody>", 1)):
        invoke("--find", "101", page=bad, code=6)
    # Keep the original punctuation-insensitive substring search available for numbers.
    assert invoke("--contains", "2026-10")["results"] == invoke("--find", "101")["results"]
    assert invoke("--contains", "24")["results"] == invoke("--find", "bay")["results"]
    invoke("--find", "101", "--contains", "10", code=2)
    invoke("--contains", " — ", code=2)
    orphan = '<a href="https://nt.gov.au/_media/docs/lost.pdf">Local NtM 2026-102 Missing</a>'
    invoke(page=PAGE.replace("</tbody>", "</tbody>" + orphan, 1), code=6)
    invoke("--find", "2026-10", code=2)
    assert len(invoke("--find", "2026")["results"]) == 1
    assert invoke("--type", "permanent", "--find", "bay")["results"][0]["section"] == "coastal"
    invoke("--type", "Temporary", "--section", "coastal", code=2)
    invoke("--type", "other", code=2)
    for bad in (PAGE.replace("example.pdf", "example.htm"), PAGE.replace("https:", "other:", 1),
                PAGE.replace("<td>Temporary</td>", ""), PAGE.replace("Local NtM", "Untitled"),
                PAGE.replace("Example &amp; Sample", "Example &amp; Sample</a> extra"),
                PAGE.replace('<a href=', '<span data-url=', 1).replace("</a>", "</span>", 1)):
        data = invoke(page=bad)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert "101" in data["meta"]["warning"]
        assert len(data["results"]) == 1 and data["results"][0]["section"] == "coastal"
        invoke("--find", "101", page=bad, code=6)
    invoke(page=PAGE.replace("</tbody>", "Unavailable</tbody>", 1), code=6)


if __name__ == "__main__":
    check_answers()
    check_redirects()
    check_empty()
    import cli
    assert cli.search_key("Hawke’s Bāy–2026") == cli.search_key("Hawkes Bay 2026")
    assert cli.search_key(" \u200b’ ") == ""

    checks()
    raise SystemExit(run_contract_test(SKILL))
