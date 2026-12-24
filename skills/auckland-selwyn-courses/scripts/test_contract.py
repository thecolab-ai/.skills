#!/usr/bin/env python3
"""Offline checks for Selwyn course details and pagination and errors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import re
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import BODY, fixture


def invoke(code, args=(), body=BODY, error=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_text", return_value=body, side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check_isolated_failures():
    record = BODY[BODY.index('<li class="arlo-cf">'):BODY.index('</script>') + len('</script>')]
    second = record.replace("Test", "Second").replace("1-example/", "2-example/")
    page = BODY.replace(record, record + second).replace('{"position":1}', '{"position":1},{"position":2}')
    for pattern in (r'<div class="arlo-offers">.*?</div>', r'"lowPrice":"45.00",',
                    r',\s*"offers":\{.*?\}'):
        body, removed = re.subn(pattern, "", page, count=1)
        assert removed == 1, pattern
        rows = invoke(0, body=body)["results"]
        assert [row["advertised_fee"] for row in rows] == [None, "$45.00 incl. GST"]

    bad_start = page.replace("2027-02-09T19:00:00+13:00", "", 1)
    for body in (bad_start, page.replace("Example Hall", "", 1)):
        result = invoke(0, body=body)
        assert [row["title"] for row in result["results"]] == ["Second & Learn"]
        meta = result["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"] == ["Test & Learn"]
        assert meta["total"] == 2 and meta["returned"] == 1
        assert "Partial" in meta["notice"] and "Test & Learn" in meta["notice"]
    invoke(6, body=bad_start.replace("Test &amp;", "Different"))
    invoke(6, body=page.replace('"@type":"Event"', '"@type":"Other"', 1))


def check_page_count():
    next_url = cli.BASE + "page/2/"
    last_url = cli.BASE + "page/14/"
    last_link = f"<a class='page-numbers' href='{last_url}'>14</a>"
    bar = ('<span aria-current="page" class="page-numbers current">1</span>'
           f'<a class="page-numbers" href="{next_url}">2</a>'
           '<span class="page-numbers dots">&hellip;</span>'
           f'{last_link}<a class="next page-numbers" href="{next_url}">Next &raquo;</a>')
    page = BODY.replace('pagination">', 'pagination">' + bar)
    assert cli.pagination(page, 1, None) == 14
    for changed in (last_link.replace(last_url, next_url), last_link.replace("href", "data-href"),
                    last_link.replace(">14<", ">last<"), ""):
        try:
            cli.pagination(page.replace(last_link, changed), 1, None)
        except ValueError:
            continue
        raise AssertionError("Accepted an unverifiable final page")


def check():
    fixture()
    check_isolated_failures()
    check_page_count()
    result = invoke(0)
    assert result["meta"]["paging_complete"] and result["meta"]["total"] == 1
    assert invoke(0, ["--categories"])["results"][0]["code"] == "1-example"
    assert invoke(0, body=BODY.replace("NZD", "AUD"))["results"][0]["advertised_fee"] is None
    for old, new in (("</html>", ""), ("2027-02", "2026-02"), ("Tuesday", "Friday"),
                     ("+13:00", "+12:00"), ("position\":1", "position\":2"), ("Example Hall", ""),
                     ("Test &amp;", "Different"), ("EventScheduled", "EventCancelled")):
        invoke(6, body=BODY.replace(old, new))
    invoke(6, body="")
    marker = '<p class="arlo-no-results">No events to show</p>'
    empty = BODY[:BODY.index("<li")] + marker + BODY[BODY.index("</ul>"):]
    selected = empty.replace('value="1-example"', 'value="1-example" selected')
    result = invoke(0, ["--category", "1-example"], selected)
    meta = result["meta"]
    assert result["results"] == [] and meta["total"] == meta["returned"] == 0
    assert meta["paging_complete"] and meta["next_page"] is None and "latest_data" not in meta
    assert "No events to show" in meta["notice"]
    invoke(2, ["--category", "1-bad"], selected)
    invoke(6, body=empty.replace(marker, ""))
    invoke(6, body=empty.replace("No events to show", "Service unavailable"))
    previous = '<a class="prev page-numbers" href="' + cli.BASE + 'page/14/">&laquo; Previous</a>'
    beyond = empty.replace('pagination">', 'pagination">' + previous)
    invoke(2, ["--page", "15"], beyond)
    for args in (["--page", "0"], ["--category", "1-bad"], ["--category", "/path"], ["--page", "2"]):
        invoke(2, args)
    bar = ('<a class="page-numbers" href="' + cli.BASE + 'page/1/">1</a>'
           '<span aria-current="page" class="page-numbers current">2</span>')
    page = BODY.replace('pagination">', 'pagination">' + bar)
    meta = invoke(0, ["--page", "2"], page)["meta"]
    assert meta["pages"] == 2 and meta["next_page"] is None and not meta["paging_complete"]
    assert meta["total"] is None
    invoke(6, ["--page", "2"], page.replace('page/1/">1', 'page/3/">3'))
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
