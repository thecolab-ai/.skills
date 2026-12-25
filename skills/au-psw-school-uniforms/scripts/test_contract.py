#!/usr/bin/env python3
"""Exercise the CLI against reduced school and listing pages."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from smoke_test import INDEX, PAGE, ROOT, fixture
from contract_test import run_contract_test

LIST = ["uniforms", "example-college", "--page", "2"]


def run(args, code, sources):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=sources), patch.object(cli, "MIN_SCHOOLS", 1), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.INDEX) and data["meta"]["retrieved_at"].endswith("Z")
    assert "latest_data" not in data["meta"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    search = run(["find", "EXAMPLE"], 0, [INDEX])
    assert search["meta"]["returned"] == search["meta"]["total"] == 2
    assert search["meta"]["paging_complete"]
    data = run(LIST, 0, [INDEX, PAGE])
    info = data["meta"]
    assert info["partial"] and not info["paging_complete"] and info["total"] == 26 and info["returned"] == 2
    assert info["directory"]["source_url"] == cli.INDEX and info["source_url"].endswith("?page=2")
    assert data["results"][0]["url"].endswith("/example-college/products/jacket?variant=123")
    for args in (["find", "  "], ["find", "a", "--page", "1"], ["uniforms", "abc", "--page", "0"]):
        run(args, 2, [])
    for cmd in ("find", "uniforms"):
        run([cmd, "other"], 2, [INDEX])
    # One school can disappear while the remaining directory still meets the floor.
    changed = INDEX.replace('class="az-card-body"', 'class="az-card-body highlighted"', 1)
    run(["find", "example"], 6, [changed])
    run(["find", "example"], 6, [INDEX.replace('handle="example-college"', 'handle="another"')])
    for bad in ("", INDEX[:-10], INDEX.replace("example-primary-school", "example-college"),
                INDEX.replace("az-card-body", "card"), INDEX.replace("<html>", '<html><link rel="next">'),
                INDEX.replace("</html>", "<a href='?page=2' rel='next'>2</a></html>")):
        run(LIST, 6, [bad])
    for bad in ("", PAGE[:-10], PAGE.replace("26 items", "27 items"), PAGE.replace("prev", "next"),
                PAGE.replace("page=2", "page=1"), PAGE.replace('data-page="2"', 'data-page="1"'),
                PAGE.replace("95.20", "90.20"), PAGE.replace("AUD", "NZD"), PAGE.replace("regular", "sale"),
                PAGE.replace("Example College", "Another School"), PAGE.replace("example-college/products", "other/products"),
                PAGE.replace("clips?", "jacket?"), PAGE.replace("price-item--min", "price-item--regular"),
                PAGE.replace("</html>", "<a class='next' href='?page=3'>More</a></html>")):
        run(LIST, 6, [INDEX, bad])
    grid = "<results-list><h2>No products found.</h2></results-list>"
    empty = PAGE[:PAGE.index("<li id=")] + grid + PAGE[PAGE.index("</html>"):]
    empty = empty.replace("?page=2", "").replace('<link rel="prev" href="/collections/example-college?page=1">', "")
    empty = empty.replace("26 items", "0 items")
    doc = run(LIST[:2], 0, [INDEX, empty])
    assert doc["results"] == [] and doc["meta"]["total"] == 0
    for bad in (empty.replace("No products found.", "<!-- No products found. -->"),
                empty.replace("No products found.", "No products found. Products could not be loaded."),
                empty.replace("</h2>", "</h2></tr>"), empty.replace(grid, ""),
                empty.replace("</html>", "<p>Service unavailable</p></html>"),
                empty.replace("</html>", "<a rel='next' href='?page=2'>2</a></html>")):
        run(LIST[:2], 6, [INDEX, bad])
    run(LIST, 5, [cli.nzfetch.FetchError("timeout")])
    run(LIST, 4, [INDEX, cli.nzfetch.Blocked("403")])
    limited = cli.nzfetch.RateLimited("429", retry_after="20")
    assert run(LIST, 4, [INDEX, limited])["error"]["retry_after"] == "20"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(ROOT))
