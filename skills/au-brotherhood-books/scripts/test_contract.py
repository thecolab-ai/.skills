#!/usr/bin/env python3
"""Check exact edition matching, duplicate copies, changed labels and outages."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from smoke_test import ROOT, ISBN, SEARCH, BOOK, fixture
from contract_test import run_contract_test


def run(code, sources, isbn=ISBN):
    out = io.StringIO()
    with patch.object(cli, "fetch_page", side_effect=sources), redirect_stdout(out):
        assert cli.main([isbn, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
    assert "latest_data" not in data["meta"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    data = run(0, [SEARCH, BOOK], "978-1-76078-902-2")
    info = data["meta"]
    assert info["paging_complete"] and info["total"] == info["returned"] == 2 and info["search"]["total"] == 1
    assert data["results"][0]["isbn13"] == ISBN
    run(2, [], "9781760789021")
    run(2, [], "123")
    year = '<td class="col data" data-th="Publication&#x20;Year">2020</td>'
    row, = run(0, [SEARCH, BOOK.replace("</tr>", year + "</tr>")], "“978‑1–76078—902–2”")["results"]
    assert row["publication_year"] == "2020" and row["copies"][0]["year"] == "2016"
    for old, new, sku, remaining in (("Condition", "Grade", "AA-01", "2020"),
                                      ("AA-02", "", "unknown ID", "2016"),
                                      ("Qty", "Other", "AA-01", "2020"),
                                      ("2020", "", "AA-02", "2016"),
                                      ("8.00", "9.50", "AA-01", "2020")):
        data = run(0, [SEARCH, BOOK.replace(old, new, 1)])
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and sku in meta["skipped"][0]
        assert meta["total"] == 2 and meta["returned"] == 1
        assert data["results"][0]["copies"][0]["year"] == remaining
    run(2, [SEARCH.replace("example-" + ISBN, "other-9781743548059")])
    for bad in ("", SEARCH[:-10], SEARCH.replace(">1</span> Item", ">2</span> Items"),
                SEARCH.replace("example-", "example/"), SEARCH.replace("www.", "bad."),
                SEARCH.replace("<html>", '<html><link rel="next">')):
        run(6, [bad])
    same = run(0, [SEARCH, BOOK.replace("2020", "2016")])["results"][0]["copies"]
    assert len(same) == 2 and same[0] == same[1]
    # A row missing both its wrapper and quantity must not silently reduce the total.
    orphan = BOOK.replace("copy-row", "other", 1).replace("Qty", "Other", 1)
    run(6, [SEARCH, orphan])
    for bad in ("", BOOK[:-10], BOOK.replace("AUD", "USD"), BOOK.replace("In stock", "Unavailable"),
                BOOK.replace("AA-02", "AA-01"), BOOK.replace("Condition", "Grade"),
                BOOK.replace("copy-row", "other", 1), BOOK.replace("2020", "").replace("2016", ""), BOOK.replace("example-", "other-"),
                BOOK.replace("8.00", "9.50"), BOOK.replace(">" + ISBN, ">9781743548059")):
        run(6, [SEARCH, bad])
    run(5, [cli.nzfetch.FetchError("timeout")])
    run(4, [SEARCH, cli.nzfetch.Blocked("403")])
    limited = cli.nzfetch.RateLimited("429", retry_after="20")
    assert run(4, [SEARCH, limited])["error"]["retry_after"] == "20"


def check_empty():
    isbn = "9780000000002"
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    notice = empty[empty.index('<div class="message notice">'):empty.index("</main>")].strip()
    run(6, [empty])
    suggestion = ('<dl class="block"><dt class="title">Did you mean</dt>'
                  f'<dd class="item"><a href="{cli.SEARCH}?q={ISBN}"\n >{ISBN}</a></dd></dl>')
    suggested = empty.replace("no results.", "no results." + suggestion)
    assert run(0, [suggested], isbn)["results"] == []
    for bad in (suggested.replace(ISBN, isbn), suggested.replace("?q=", "?other="),
                suggested.replace("</dl>", "</dl>Unavailable"), suggested.replace("no results.", "no response.")):
        run(6, [bad], isbn)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.SEARCH)):
        assert cli.lookup([isbn])["error"]["code"] == 6
    for bad in ("<!--" + notice + "-->", "<template>" + notice + "</template>",
                notice + "Unavailable", notice + "<a rel='next'>Next</a>"):
        run(6, [empty.replace(notice, bad)], isbn)
    for wrapper in ('<div hidden>', '<div aria-hidden="true">', '<div style="display: none">'):
        run(6, [empty.replace(notice, wrapper + notice + "</div>")], isbn)
    run(6, [SEARCH.replace("product-item-link", "renamed")])
    for flags in ([], ["--json"]):
        with patch.object(cli, "fetch_page", return_value=empty), redirect_stdout(io.StringIO()) as out:
            assert cli.main([isbn, *flags]) == 0, out.getvalue()
        assert "None listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


if __name__ == "__main__":
    check_empty()
    checks()
    raise SystemExit(run_contract_test(ROOT))
