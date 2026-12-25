#!/usr/bin/env python3
"""Run the CLI offline against synthetic programme cards and selectors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixture

LIST = SAMPLE["listing"]
TIMES = SAMPLE["sessions"]


def check(code, page, *args):
    def reply(url, **kwargs):
        if isinstance(page, Exception):
            raise page
        return page.encode(), "text/html", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    fixture()
    args = ["search", "Test"]
    check(0, LIST, *args)
    assert check(0, TIMES, "sessions", "example")["results"][0]["start"].endswith("13:30+10:30")
    with patch.object(cli, "SIZE", 1):
        first = LIST.replace("1</span> results", '2</span> results<a href="/p2" aria-label="Next">Next</a>')
        assert check(0, first, *args)["meta"]["next_page"] == 2
        last = check(0, LIST.replace("1</span>", "2</span>"), *args, "--page", "2")
        assert last["meta"]["paging_complete"] and not last["meta"]["complete"]
    box = '<input type="search" name="keywords" value="Test">'
    notice = '<div class="mb-24 no-results"><p class="heading-4">No results were found</p></div>'
    empty = f'<html><body><main><form>{box}</form>{notice}</main></body></html>'
    data = check(0, empty, *args)
    assert data["results"] == []
    from contract_test import assert_empty_text
    with patch.object(cli, "lookup", return_value=data):
        assert_empty_text(cli.main, [], "No shows listed for this search")
    for bad in (f"<!--{notice}-->", f"<template>{notice}</template>", f"<div hidden>{notice}</div>", "<div hidden/>" + notice,
                f"<details><summary>More</summary>{notice}</details>", "<style>.no-results{display:none}</style>" + notice,
                notice + "<p>The search is still loading</p>", notice + '<button data-href="?page=2">Next</button>'):
        check(6, empty.replace(notice, bad), *args)
    for bad in (box.replace("search", "hidden", 1), box.replace("value=", "placeholder="), box.replace("Test", "Other"),
                f"<div hidden>{box}</div>"):
        check(6, empty.replace(box, bad), *args)
    for link in ("<a rel='next' href='/p2'>2</a>", '<a aria-label="Next" href="/p2">2</a>',
                 "<a href='/p2'><b>Next</b></a>"):
        check(6, empty.replace("</html>", link + "</html>"), *args)
        check(6, LIST.replace("</html>", link + "</html>"), *args)
    for bad in ("<p>Unable to load shows</p>", "</div>", "<div>"):
        check(6, empty.replace("</html>", bad + "</html>"), *args)
    missing = LIST.split("<article>")[0]
    check(6, missing + '<!--<p>No results were found</p>--></html>', *args)
    check(6, missing + '<p>No results were found</p></html>', *args)
    check(2, LIST, "sessions", "../other")
    check(6, "<h1>Voucher</h1></html>", "sessions", "voucher")
    check(6, LIST, "search", "wrong")
    for name in ("<input type=\"hidden\" name", "<div hidden><input name"):
        check(6, LIST.replace("<input name", name), *args)
    for bad in (LIST[:-10], LIST.replace("27-01-04", "27-01-01"), LIST.replace("card__link", "link"),
                LIST.replace("1</span> results", "2</span> results")):
        check(6, bad, *args)
    for bad in (TIMES.replace("2 shows", "1 show"), TIMES.replace("Sunday", "Monday"),
                TIMES.replace("7:00pm", "1:30pm"), TIMES.replace("03-01-2027", "03-02-2027", 1)):
        check(6, bad, "sessions", "example")
    check(4, cli.nzfetch.Blocked("403"), *args)
    limited = check(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), *args)
    assert limited["error"]["retry_after"] == "120"
    check(5, cli.nzfetch.FetchError("timeout"), *args)
    print("[PASS] filters, pagination, session reconciliation, broken pages and outages")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
