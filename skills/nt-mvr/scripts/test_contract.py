#!/usr/bin/env python3
"""Check unusual schedules, empty tables and errors offline."""
from contextlib import redirect_stdout
import io
import json
import re
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import PAGE, SKILL, fixture


def invoke(name="Darwin", page=PAGE, failure=None, code=0):
    with patch.object(cli, "fetch_page", return_value=page, side_effect=failure), redirect_stdout(io.StringIO()) as out:
        assert cli.main([name, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    data = invoke()
    meta = data["meta"]
    assert meta["returned"] == meta["total"] == meta["closure_rows"] == 1 and meta["paging_complete"]
    assert meta["latest_data"].startswith("2025-11-25") and "unknown" in meta["note"]
    row, = data["results"]
    assert row["address"] == "1 Example Road, Example NT 0800"
    assert row["site_alerts"] == [{"text": "Example dates", "links": ["https://nt.gov.au/ntg-christmas-closures"]}]
    for body in ("", "<tbody></tbody>"):
        page = re.sub("<tbody>.*?</tbody>", body, PAGE).replace("Darwin", "Tennant Creek")
        data = invoke("tennant creek", page)
        assert data["results"][0]["listed_closures"] is None and data["results"][0]["opening_hours"]
        assert data["meta"]["source_url"].endswith("mvr-tennant-creek")
    invoke("missing", code=2)
    invoke("", code=2)
    for page in ("", PAGE[:-20], PAGE.replace("</html>", '<a rel="nofollow NEXT" href="?page=2">More</a></html>'),
                 PAGE.replace("Darwin", "Other"), PAGE.replace("Closed", ""),
                 PAGE.replace("Status", "Type"), PAGE.replace("<tbody>", "<tbody><tr>"),
                 PAGE.replace("https:", "other:"), PAGE.replace("<h2>Contact", "<h2>Post"),
                 PAGE.replace("2025-", "2099-"), PAGE.replace("</body>", '<a rel="next">'),
                 re.sub("<ul>.*?</ul>", "", PAGE), PAGE.replace("By appointment only.", "")):
        invoke(page=page, code=6)
    invoke(failure=cli.nzfetch.Blocked("403"), code=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="20"), code=4)
    assert limited["error"]["retry_after"] == "20"


def check_empty():
    def branch(office):
        block = (SKILL / f"tests/fixtures/empty-{office}.html").read_text()
        page = re.sub(r'<div id="closuresTable">.*?</div>', block, PAGE, flags=re.S)
        return page.replace("Darwin", office.title())

    assert invoke("yulara", branch("yulara"))["results"][0]["listed_closures"] is None
    empty = branch("darwin")
    for flags in (["--json"], []):
        args = ["Darwin"] + flags
        with patch.object(cli, "fetch_page", return_value=empty), redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"][0]["listed_closures"] is None and data["results"][0]["opening_hours"]
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    for issue in ("<a rel='next'>", "Unable to load"):
        invoke(page=empty.replace("</table>", "</table>" + issue), code=6)
    assert invoke(page=empty.replace("</thead>", "</thead><tbody></tbody>"))["meta"]["closure_rows"] == 0
    invoke(page=empty.replace("</thead>", "</thead><tbody>Unavailable</tbody>"), code=6)
    invoke(page=empty.replace("<thead>", "Maintenance<thead>"), code=6)


def check_redirects():
    url = cli.ROOT + "/mvr-darwin"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url + "/")):
        assert cli.fetch_page(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url.rsplit("/", 1)[0])):
        with TestCase().assertRaises(ValueError):
            cli.fetch_page(url)


def check_answers():
    contact = '<p>Phone:&nbsp;<a href="tel:123456">123 456</a> (weekdays except holidays)</p>'
    page = PAGE.replace('</body>', contact + '</body>')
    row = invoke("“MVR Dārwin”", page)["results"][0]
    assert row["phone_contact"] == "Phone: 123 456 (weekdays except holidays)"
    unrelated = page.replace("<p>Phone:", "<h2>Other services</h2><p>Phone:")
    assert invoke(page=unrelated)["results"][0]["phone_contact"] is None
    with_class = page.replace("<p>Phone:", '<p class="contact">Phone:')
    assert invoke(page=with_class)["results"][0]["phone_contact"] == row["phone_contact"]
    for outside in ("<td>13 October</td><td>Closed</td>", "Unable to load additional dates"):
        invoke(page=page.replace("</tbody>", "</tbody>" + outside), code=6)
    styled = page.replace("<h3>Closures", '<h3 class="title">Closures').replace("<tr>", '<tr class="row">')
    assert invoke(page=styled)["results"] == [row]
    branch = PAGE.replace("Darwin", "Casuarina (post shop)")
    assert invoke("Casuarina (post shop)", branch)["meta"]["source_url"].endswith("mvr-casuarina")
    assert invoke("Ālice–Springs", PAGE.replace("Darwin", "Alice Springs"))["results"]
    invoke("MVR unknown", code=2)
    bad = "<tr><td>13 October</td></tr><tr><td>14 October</td><td></td></tr>"
    partial = invoke(page=page.replace("</tbody>", bad + "</tbody>"))
    assert partial["results"][0]["listed_closures"] == row["listed_closures"]
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 2
    assert all(day in partial["meta"]["warning"] for day in ("13 October", "14 October"))
    invoke(page=page.replace("</tbody>", "Unavailable</tbody>"), code=6)
    with patch.object(cli, "fetch_page", return_value=page.replace("</tbody>", bad + "</tbody>")), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["Darwin"]) == 0
    assert row["phone_contact"] in out.getvalue() and "Skipped 2" in out.getvalue()


if __name__ == "__main__":
    check_answers()
    check_redirects()
    check_empty()
    checks()
    raise SystemExit(run_contract_test(SKILL))
