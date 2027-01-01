#!/usr/bin/env python3
"""Offline listing, sale and pagination checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, check_fixture
from contract_test import audit_skill


def run(args, code, page=PAGE):
    output = StringIO()
    with patch.object(cli, "read_source", side_effect=[page]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def checks():
    check_fixture()
    args = ["--page", "2"]
    assert "Personal" in run(args, 0)["meta"]["licence"]
    for bad in (["missing"], ["--page", "0"], args + ["--unknown"]):
        run(bad, 2)
    run([], 6)
    empty = PAGE[:PAGE.index("<li ")] + PAGE[PAGE.index("</ul>"):]
    run(args, 2, empty.replace("14", "12"))
    for page in ("", PAGE[:-10], PAGE.replace("NZD", "AUD"), PAGE.replace("14", "15", 1),
                 PAGE.replace("viewed 14", "viewed 12"), PAGE.replace("prev", "next"),
                 PAGE.replace("example-b", "example-a"), PAGE.replace("price__current", "old-price")):
        run(args, 6, page)
    more = '<link rel="next" href="/collections/sale?page=3">'
    longer = PAGE.replace("14", "25").replace("viewed 25", "viewed 24")
    run(args, 6, longer)
    m = run(args, 0, more + longer)["meta"]
    assert m["next_page"] == 3 and not m["paging_complete"] and m["skipped_count"] == 10
    start = PAGE.index("<article")
    end = PAGE.index("</article>") + len("</article>")
    for left, right in (("<div hidden>", "</div>"), ("<template>", "</template>"), ("<del>", "</del>")):
        wrapped = PAGE[:start] + left + PAGE[start:end] + right + PAGE[end:]
        result = run(args, 0, wrapped)
        assert result["meta"]["partial"] and result["meta"]["skipped"] == ["page 2 card 1"]
        assert result["meta"]["returned"] == 1 and result["results"][0]["name"] == "Sample B"
    for old, new in (("$12.00", "$0.00"), ("$12.00", "$24.00"), ("$12.00", "$9.1"),
                     ("$12.00", "<del>$12.00</del>"), ('<article class', '<article hidden class'),
                     ("example-a", "other"), ("Sold out", "unknown"), ("price__current", "missing")):
        bad = PAGE.replace(old, new, 1)
        result = run(args, 0, bad)
        assert result["meta"]["partial"] and result["meta"]["skipped"] == ["page 2 card 1"]
        assert result["meta"]["returned"] == 1 and result["results"][0]["name"] == "Sample B"
    out = StringIO()
    with patch.object(cli, "read_source", return_value=bad), redirect_stdout(out):
        assert cli.main(args) == 0
    assert "Partial. Skipped 1 page 2 card 1" in out.getvalue()
    run(args, 4, cli.nzfetch.Blocked("403"))
    run(args, 5, cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
    assert run(args, 4, limited)["error"]["retry_after"] == "20"


def check_empty_listing():
    empty = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_text()
    # The previous layout provided independent header, grid and viewed counts.
    import re
    old = re.sub('<link rel="prev".*?>', "", PAGE.replace("?page=2", "").replace("14", "0"))
    old = old[:old.index("<li ")] + old[old.index("</ul>"):]
    assert run([], 0, old)["results"] == []
    for bad in (old.replace('data-total="0"', 'data-total="1"'), old.replace("viewed 0", "viewed 1"),
                old.replace("</ul>", "unable to load</ul>"), old.replace("</html>", "<link rel='next'></html>")):
        run([], 6, bad)
    # The live empty filters include data-unavailable attributes.
    data = run([], 0, empty)
    assert data["results"] == [] and data["meta"]["total"] == 0
    carousel = ('<div id="shopify-section-template--1__product-carousel"><section class="new-in__band">'
                '<article class="product-card"></article></section></div>')
    assert run([], 0, empty.replace("</html>", carousel + "</html>"))["results"] == []
    with patch.object(cli, "read_source", return_value=empty), redirect_stdout(StringIO()) as out:
        assert cli.main([]) == 0 and "No sale products listed" in out.getvalue()
    for bad in (empty.replace("0 products", "1 product"), empty.replace("No products found", "Unavailable"),
                empty.replace("</html>", "Under maintenance</html>"),
                empty.replace("</html>", '<article class="product-card"></article></html>'),
                empty.replace("data-empty", "data-grid-list"), empty.replace("data-results", "data-loading"),
                empty.replace("</html>", "<link rel='next' href='?page=2'></html>"),
                empty.replace("</html>", '<ul class="product-grid__list" data-grid-list></ul></html>')):
        run([], 6, bad)
    run(["--page", "2"], 6, empty.replace("/collections/sale", "/collections/sale?page=2"))


def check_redirects():
    body = PAGE.encode()

    def read(destination, payload=body):
        def reply(url, **kwargs):
            return payload, "text/html", destination(url)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            data = cli.lookup(["--page", "2"])
        return data.get("error", {}).get("code", 0)

    def equivalent(url):
        path, query = url.split("?")
        return path + "/?" + "&".join(reversed(query.split("&")))

    assert read(equivalent) == 0
    assert read(lambda url: url.split("?")[0]) == 6
    assert read(lambda url: url, b"") == 6
    assert read(lambda url: url.replace("page=2", "page=1")) == 6


if __name__ == "__main__":
    check_redirects()
    check_empty_listing()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["current price", "offer labels", "paging", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
