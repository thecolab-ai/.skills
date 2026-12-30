#!/usr/bin/env python3
"""Offline CLI and parser contract."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import sample, check_fixture


def run(cmd, responses, code):
    output = StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=responses), redirect_stdout(output):
        assert cli.main([*cmd, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE + "/")
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    page = sample("book.html")
    url = cli.PRODUCT + "sample-example"
    cmd = ["book", url]
    valid = run(cmd, [(page, "text/html", url)], 0)
    run(cmd, [(page, "text/html", url + "/")], 0)
    run(["book", url + "/"], [(page, "text/html", url)], 0)
    run(cmd, [(page.replace(b"</main>", b"<a rel=next>More</a></main>"), "text/html", url)], 6)
    assert all(valid["results"][0][key] is None for key in ("byline", "publisher", "pages"))
    details = (b"<h2>by<!-- --> <a>A. Writer  </a> &amp; <a> B. Artist (illustrator)</a></h2>"
               b"<span>Publisher</span><p>A &amp; B Press</p><span>Pages:</span><p>48</p>")
    full = page.replace(b"</h1>", b"</h1>" + details)
    for book in (url + "#description", "‘Sāmple–Example’"):
        data = run(["book", book], [(full, "text/html", url)], 0)
        row, = data["results"]
        assert row["url"] == data["meta"]["source_url"] == url
        assert row["byline"] == "A. Writer & B. Artist (illustrator)"
        assert row["publisher"] == "A & B Press" and row["pages"] == "48"
    # Optional additions must not cost us a previously readable edition.
    for key, bad in (("publisher", full.replace(b"A &amp; B Press", b"")),
                     ("publisher", full.replace(b"</main>", b"<span>Publisher</span><p>Other</p></main>")),
                     ("pages", full.replace(b"<p>48</p>", b"<p><del>48</del></p>"))):
        row, = run(cmd, [(bad, "text/html", url)], 0)["results"]
        assert row[key] is None
        for field in ("isbn", "title", "price_nzd", "auckland", "wellington", "format", "published"):
            assert row[field] == valid["results"][0][field]
    double = cli.PRODUCT + "sample--example"
    run(["book", "Sāmple--Example"], [(page, "text/html", double)], 0)
    commented = full.replace(details, b"<!--" + details.replace(b"<!-- -->", b"") + b"-->")
    assert run(cmd, [(commented, "text/html", url)], 0)["results"] == valid["results"]
    withdrawn = full.replace(b"A. Writer", b"<del>A. Writer</del>")
    assert run(cmd, [(withdrawn, "text/html", url)], 0)["results"][0]["byline"] is None
    run(["book", url + "?variant=1#description"], [], 2)
    assert valid["meta"]["stock_updated_at"] is None
    assert "latest_data" not in valid["meta"]
    price = b"<span>$<!-- -->35.00</span>"
    run(cmd, [(page.replace(price, b"<del>" + price + b"</del>"), "text/html", url)], 6)
    sparse = page.replace(b"35.00", b"0.00")
    for label in (b"Format", b"Published:"):
        line, = [line for line in page.splitlines() if label in line]
        run(cmd, [(page.replace(line, line + line), "text/html", url)], 6)
        run(cmd, [(page.replace(line, line.split(b"<p")[0]), "text/html", url)], 6)
        sparse = sparse.replace(line, b"")
        row, = run(cmd, [(sparse, "text/html", url)], 0)["results"]
        assert row["format"] is None and row["price_nzd"] == "0.00"
        assert row["published"] == ("Aug 2026" if label == b"Format" else None)
    for token in (b"<h1", b"AUCK", b"WGTN", b"NZD", b"ISBN:", b"35.00", b"</main>", b"</html>"):
        run(cmd, [(page.replace(token, b""), "text/html", url)], 6)
    run(cmd, [(page, "text/html", cli.BASE + "/")], 6)
    run(["book", "../cart"], [], 2)
    run(["covers", "--page", "2"], [], 2)
    run(["covers"], [(b"<html><main></main></html>", "text/html", cli.BASE + "/")], 6)
    run(["book", "missing"], [cli.nzfetch.UnexpectedReply("HTTP 404")], 6)
    run(cmd, [cli.nzfetch.FetchError("timeout")], 5)
    run(cmd, [cli.nzfetch.Blocked("blocked")], 4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(cmd, [limited], 4)["error"]["retry_after"] == "120"


def check_empty():
    url = cli.BASE + "/"
    grid = sample("grid.html")
    # Removing both sets of cards leaves the tabs and responsive wrappers.
    stripped = (b"<html><main><div><button>What&#x27;s New</button><button>Top Sellers</button></div>"
                b'<div class="mt-8 hidden grid-cols-3 items-center justify-between gap-x-4 gap-y-10 xl:grid"></div>'
                b'<div class="mt-5 grid grid-cols-2 items-center justify-between gap-x-4 gap-y-10 xl:hidden"></div>'
                b"</main></html>")
    empty = run(["covers"], [(stripped, "text/html", url)], 0)
    assert empty["results"] == [] and "unknown" in empty["meta"]["note"]
    assert empty["meta"]["partial"]
    for bad in (stripped.replace(b"<main>", b"<!--<main>").replace(b"</main>", b"</main>-->"),
                stripped.replace(b"</main>", b"<a href='/products/sample-example'>Book</a></main>"),
                stripped.replace(b"</main>", b"Unable to load</main>"), b"",
                grid.replace(b"id=", b"data-original="),
                grid.replace(b"</main>", b"<a rel='next'></a></main>")):
        run(["covers"], [(bad, "text/html", url)], 6)
    for message in (b"Scheduled maintenance", b"Something went wrong", b"Failed to load"):
        run(["covers"], [(stripped.replace(b"</main>", message + b"</main>"), "text/html", url)], 6)
    ambiguous = grid.replace(b"</a>", b'</a><a href="/products/another-edition"></a>', 1)
    run(["covers"], [(ambiguous, "text/html", url)], 6)
    good = b'<div id="gid://shopify/Product/456"><img alt="Next"><a href="/products/next"></a></div>'
    for broken in (grid.replace(b'alt="Sample &amp; Example"', b''), ambiguous,
                   grid.replace(b'Sample &amp; Example', b'Other', 1)):
        mixed = broken.replace(b"</main>", good + b"</main>")
        data = run(["covers"], [(mixed, "text/html", url)], 0)
        assert [r["handle"] for r in data["results"]] == ["next"]
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 2
        assert all(r["product_id"] == "123" and r["reason"] for r in data["meta"]["skipped"])
    damaged = grid.replace(b"123", b"unreadable", 1)
    data = run(["covers"], [(damaged, "text/html", url)], 0)
    assert len(data["results"]) == data["meta"]["skipped_count"] == 1
    assert data["meta"]["skipped"][0]["handle"] == "sample-example"
    alt = grid.replace(b'Sample &amp; Example', '“Sāmple–&amp; Example”'.encode(), 1)
    data = run(["covers"], [(alt, "text/html", url)], 0)
    assert data["meta"]["total"] == 1 and not data["meta"]["partial"]
    paged = grid.replace(b"</main>", b'<a rel="nofollow next">More</a></main>')
    run(["covers"], [(paged, "text/html", url)], 6)
    run(["covers"], [(grid, "text/html", cli.BASE)], 0)
    run(["covers"], [(grid, "text/html", url + "?page=2")], 6)


if __name__ == "__main__":
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["book", "covers", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
