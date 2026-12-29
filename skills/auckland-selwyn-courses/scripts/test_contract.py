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
    with redirect_stdout(out), patch.object(cli, "fetch_text", return_value=body, side_effect=error):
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
    for broken, label in ((bad_start.replace("Test &amp;", "Different"), "Different Learn"),
                          (page.replace('"@type":"Event"', '"@type":"Other"', 1), "Test & Learn"),
                          (page.replace('"@type":"Event"', 'invalid', 1), "Test & Learn"),
                          (page.replace('1-example/', 'wrong/', 1), "Test & Learn"),
                          (page.replace('class="arlo-name"', 'class="new"', 1), "Test & Learn")):
        result = invoke(0, body=broken)
        assert [row["title"] for row in result["results"]] == ["Second & Learn"]
        assert result["meta"]["skipped"] == [label] and result["meta"]["skipped_count"] == 1


def check_fee_ranges():
    page = BODY.replace('"highPrice":"45.00"', '"highPrice":"130.00","price":"45.00"')
    data = invoke(0, body=page)
    row, = data["results"]
    assert row["advertised_fee"] == "$45.00 incl. GST"
    assert row["offer_range_nzd"] == {"low": "45.00", "high": "130.00"}
    assert "lower end" in data["meta"]["notice"]
    assert invoke(0)["results"][0]["offer_range_nzd"] is None
    for old, new in (("130.00", "40.00"), ("130.00", "unknown"), ("$45", "$46"),
                     ('"price":"45', '"price":"46'), ("$45.00", "<s>$45.00</s>"), ("NZD", "AUD")):
        row, = invoke(0, body=page.replace(old, new))["results"]
        assert row["advertised_fee"] is row["offer_range_nzd"] is None
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "fetch_text", return_value=page):
        assert cli.main([]) == 0
    assert "$45.00 to $130.00" in out.getvalue()
    hidden = page.replace('<div class="arlo-offers">', '<div hidden class="arlo-offers">')
    row, = invoke(0, body=hidden)["results"]
    assert row["advertised_fee"] is row["offer_range_nzd"] is None


def check_record_order():
    # Both scripts belong to this card. Their order does not change the Event.
    course = '<script type="application/ld+json">{"@type":"Course"}</script>'
    event = '<script type="application/ld+json">{"@type":"Event"'
    page = BODY.replace(event, course + event)
    assert invoke(0, body=page)["results"] == invoke(0)["results"]
    invoke(6, body=page.replace('"Course"', '"Event"'))


def check_category_labels():
    broken = BODY.replace("</select>", '<option value="invalid">Painting</option></select>')
    data = invoke(0, ["--categories"], broken)
    assert data["meta"]["skipped"] == ["Painting"] and data["meta"]["skipped_count"] == 1
    assert data["results"] == [dict(code="1-example", label="Example")]
    invoke(6, ["--categories"], BODY.replace("1-example", "invalid"))
    page = BODY.replace(">Example</option>", ">&ndash; Te Reo Māori’s</option>")
    chosen = page.replace('value="1-example"', 'value="1-example" selected="selected"')
    args = ["--category", "te reo-maori's"]
    with patch.object(cli, "fetch_text", side_effect=[page, chosen]) as fetch:
        data = cli.run(args)
        assert data["meta"]["category"] == "1-example" and data["meta"]["returned"] == 1
        assert [c.args[0] for c in fetch.call_args_list] == [cli.BASE, cli.BASE + "?arlo-category=1-example"]
    for wrong in (page, chosen.replace("Māori", "Other")):
        with patch.object(cli, "fetch_text", side_effect=[page, wrong]):
            assert cli.run(args)["error"]["code"] == 2
    invoke(2, args, page.replace('</select>', '<option value="2-other">Te Reo Maoris</option></select>'))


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
    check_fee_ranges()
    check_record_order()
    check_category_labels()
    check_page_count()
    result = invoke(0)
    invoke(6, body='<link rel="alternate next" href="/more">' + BODY)
    assert result["meta"]["paging_complete"] and result["meta"]["total"] == 1
    assert invoke(0, ["--categories"])["results"][0]["code"] == "1-example"
    assert invoke(0, body=BODY.replace("NZD", "AUD"))["results"][0]["advertised_fee"] is None
    for old, new in (("</html>", ""), ("2027-02", "2026-02"), ("Tuesday", "Friday"),
                     ("+13:00", "+12:00"), ("position\":1", "position\":2"), ("Example Hall", ""),
                     ("Test &amp;", "Different"), ("EventScheduled", "EventCancelled")):
        invoke(6, body=BODY.replace(old, new))
    invoke(6, body="")
    marker = '<p class="arlo-no-results">No events to show</p>'
    empty = (Path(__file__).parents[1] / "tests/fixtures/empty.html").read_text()
    category = ["--category", "283-december-2027"]
    result = invoke(0, category, empty)
    meta = result["meta"]
    assert result["results"] == [] and meta["total"] == meta["returned"] == 0
    assert meta["paging_complete"] and meta["next_page"] is None and "latest_data" not in meta
    assert "No events to show" in meta["notice"]
    invoke(2, ["--category", "1-bad"], empty)
    invoke(6, category, '<link rel="alternate next" href="/more">' + empty)
    invoke(6, category, empty.replace(marker, ""))
    invoke(6, category, empty.replace("No events to show", "Service unavailable"))
    invoke(2, [*category, "--page", "2"], empty)
    invoke(6, category, empty.replace("</html>", '<a rel="next"></a></html>'))
    invoke(6, category, empty.replace(marker, "<!--" + marker + "-->"))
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
    blocked = invoke(4, ["--category", "9999999-unknown"], error=cli.nzfetch.Blocked("HTTP 403"))
    assert "--categories" in blocked["error"]["message"]
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


def check_redirects():
    url = cli.page_url(2, "8-cooking")
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url.replace("/?", "?"))
        assert cli.fetch_text(url) == "page"
        fetch.return_value = (b"page", "text/html", cli.page_url(2, None))
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
