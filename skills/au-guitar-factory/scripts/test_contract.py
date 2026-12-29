#!/usr/bin/env python3
"""Offline catalogue checks with synthetic products in the observed card layout."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/search.html").read_text()


def run(*args, response=PAGE, code=0):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "fetch_page", side_effect=[response]) as fetch:
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(cli.SOURCE) and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    else:
        assert result["meta"]["source_url"] == fetch.call_args.args[0]
    return result


def fixtures():
    literal = run("DS–1", "--literal", response=PAGE.replace('"demo"', '"DS–1"'))
    assert "q=DS%E2%80%931&" in literal["meta"]["source_url"]
    badge = '<div class="product-card__discount"><div class="has-font-semibold">12% OFF</div></div>'
    variant = PAGE.replace('"demo"', '"D&#39;Addario DS-1"').replace("</small>", "</small>" + badge, 1)
    variant = variant.replace("has-bg-white", "other-bg", 1)
    for query in ("D’Addārio “DS–1”", "D'Addario DS-1", "D’Addario DS‑1", "‘D’Addario’ DS-1"):
        normal = run(query, response=variant)
        assert "q=D%27Addario+DS-1&" in normal["meta"]["source_url"]
        assert [r["discount_label"] for r in normal["results"]] == ["12% OFF", None]
    with patch.object(cli, "fetch_page", return_value=variant), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["D’Addario DS–1"]) == 0
    assert "12% OFF" in out.getvalue()
    data = run("demo")
    a, b = data["results"]
    assert a["price_aud"] == "$119.95" and a["crossed_out_aud"] == "$139" and a["stock_label"] == "IN STOCK"
    assert b["price_aud"] == "$1,234" and b["crossed_out_aud"] is None and b["stock_label"] == "OUT OF STOCK"
    assert "?" not in a["url"] and data["meta"]["paging_complete"]
    second = PAGE.replace("2 results", "42 results").replace("_pos=1", "_pos=41").replace("_pos=2", "_pos=42")
    nav = '<nav id="collection_pagination"><li class="is-active"><a>2</a></li><a href="">></a></nav>'
    second = second.replace("</main>", nav + "</main>")
    assert run("demo", "--page", "2", response=second)["results"][0]["position"] == 41
    run("demo", response=second, code=6)
    with patch.object(cli, "SIZE", 2):
        link = "/search?page=2&q=demo&type=product"
        nav = nav.replace(">2<", ">1<").replace('href=""', f'href="{link}"')
        first = PAGE.replace("2 results", "1000 results").replace("</main>", nav + "</main>")
        meta = run("demo", response=first)["meta"]
        assert meta["possibly_capped"] and meta["partial"] and meta["next_page"] == 2
        run("demo", response=first.replace("page=2", "page=4"), code=6)


def hostile():
    duplicate = PAGE.replace("demo-2", "demo-1").replace("IN STOCK", "PENDING")
    assert run("demo", response=duplicate, code=6)["meta"]["skipped_count"] == 2
    run("demo", "--literal", "--page", "0", code=2)
    run("demo", response=PAGE.replace("</main>", '<input name="q" value="wrong"></main>'), code=6)
    for args in [(" ",), ("demo", "--page", "0"), ("demo", "--page", "26")]:
        run(*args, code=2)
    empty = PAGE.split(cli.CARD)[0].replace("2 results", "0 results") + "No products found.</main></html>"
    run("demo", response=empty, code=6)
    beyond = empty.replace("0 results", "2 results")
    run("demo", "--page", "2", response=beyond, code=6)
    run("demo", response=beyond, code=6)
    for old, new in [("AUD", "USD"), ("2 results", "3 results"), ("demo-2", "demo-1"),
                     ("</html>", ""), ('"demo"', '"other"')]:
        run("demo", response=PAGE.replace(old, new), code=6)
    for old, new in [("$119.95", "$1,19"), ("$119.95", "From $119.95"), ("$139", "$1,39"),
                     ("$119.95", "<del>$119.95</del>"),
                     ("$119.95", '<span style="text-decoration:line-through">$119.95</span>'),
                     ("IN STOCK", "PREORDER"), ("_pos=1", "_pos=2"), ("$119.95", "")]:
        damaged = PAGE.replace(old, new)
        meta = run("demo", response=damaged)["meta"]
        assert meta["partial"] and meta["returned"] == 1 and meta["skipped"][0]["position"] == 1
        assert meta["skipped_count"] == 1 and meta["skipped"][0]["title"] == "Sample pedal 1"
    run("demo", response=cli.nzfetch.Blocked("403"), code=4)
    run("demo", response=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="60")
    assert run("demo", response=limited, code=4)["error"]["retry_after"] == "60"


def check_empty():
    legacy = (PAGE.split(cli.CARD)[0].replace("2 results", "0 results")
              + '<div id="product_grid"><div class="column is-full"><p>No products found.</p></div></div></main></html>')
    assert run("demo", response=legacy)["results"] == []
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    term = "next zzqxv918381"
    for flags in (["--json"], []):
        args = [term] + flags
        out = io.StringIO()
        with (patch.object(cli, "fetch_page", side_effect=[empty]),
              redirect_stdout(out)):
            assert cli.main(args) == 0, out.getvalue()
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "No products listed" in text
    run(term, response="<link rel='next' href='?page=2'>" + empty, code=6)
    run(term, "--page", "2", response=empty, code=2)
    run(term, response=empty.replace(f'value="{term}"', 'value="unrelated"'), code=6)
    run(term, response=empty.replace("</main>", "<h1>Service unavailable</h1></main>"), code=6)
    for bad in (empty.replace(term, "other"), empty.replace("0 results", "2 results"),
                empty.replace("</main>", "<p>Maintenance, try again later</p></main>"),
                empty.replace("</main>", "<p>Shop offline</p></main>"),
                empty.replace("</main>", "<a rel='next'></a></main>"),
                empty.replace("</main>", "Unavailable</main>"),
                empty.replace("</main>", '<div id="product_grid"></div></main>')):
        run(term, response=bad, code=6)
    run("demo", response=PAGE.replace(cli.CARD, "<section>"), code=6)


def check_redirects():
    from unittest import TestCase
    url = cli.SOURCE + "?q=red+guitar&type=product&page=1"
    equivalent = cli.SOURCE + "/?type=product&q=red%20guitar"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', equivalent)):
        assert cli.fetch_page(url) == "page"
    for target in (cli.SOURCE, cli.SOURCE + "?q=red+guitar", url.replace("page=1", "page=2"), url + "&q=other"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', target)):
            with TestCase().assertRaises(ValueError):
                cli.fetch_page(url)


if __name__ == "__main__":
    check_redirects()
    check_empty()
    report = audit_skill(ROOT)
    fixtures()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
