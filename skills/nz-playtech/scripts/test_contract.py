#!/usr/bin/env python3
"""Check listing pagination, labels and source errors offline."""
import io
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, check_fixture


def run(code, *args, source=SAMPLE, query="sample", final=None):
    output = StringIO()

    def fetch(url, **kwargs):
        if isinstance(source, Exception):
            raise source
        return source.encode(), "text/html", final or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(output):
        assert cli.main([query, *args, "--json"]) == code, output.getvalue()
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.SEARCH)
    assert result["meta"]["retrieved_at"].endswith("Z") and "latest_data" not in result["meta"]
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    result = run(0, source=SAMPLE.replace("Sold Out", "View product"))
    assert result["meta"]["paging_complete"] and result["results"][1]["availability_labels"] is None
    assert result["results"][0]["url"] == cli.BASE + "/products/example"
    with patch.object(cli, "SIZE", 2):
        multiple = SAMPLE.replace("2 results", "4 results")
        assert run(0, source=multiple)["meta"]["next_page"] == 2
        second = multiple.replace("&ndash; Playtech", "&ndash; Page 2 &ndash; Playtech")
        second = second.replace("_pos=1", "_pos=3").replace("_pos=2", "_pos=4")
        info = run(0, "--page", "2", source=second)["meta"]
        assert info["next_page"] is None and not info["paging_complete"]
        run(6, "--page", "2", source=multiple)
        run(6, "--page", "2", source=second, final=cli.SEARCH + "?q=sample&type=product")
    run(2, "--page", "0")
    empty = SAMPLE.split("<motion-list>")[0].replace("2 results", "0 results") + "No results found for sample</html>"
    run(6, source=empty)
    for old, new in (("2 results", "3 results"), ("NZD", "AUD"), ("_pos=1", "_pos=2"),
                     ("</html>", ""), ("sample", "other")):
        run(6, source=SAMPLE.replace(old, new))
    run(6, source="")
    run(4, source=cli.nzfetch.Blocked("403"))
    run(5, source=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, source=limited)["error"]["retry_after"] == "60"


def check_cards():
    quoted = SAMPLE.replace(" - Preorder", "“Preorder”")
    card = run(0, source=quoted)["results"][0]
    assert card["availability_labels"] == [card["title"]]
    for button in ('<button disabled hidden>Sold Out</button>', '<span>Previously Sold Out</span>'):
        source = SAMPLE.replace('<button disabled="disabled">Sold Out</button>', button)
        assert run(0, source=source)["results"][1]["availability_labels"] is None
    run(6, source=SAMPLE.replace("<html>", "<html>Search is temporarily unavailable"))
    specs = ('<scroll-shadow class="product-card__spec"><div>Example 8GB<p>Graphics Card</p></div>'
             '<div>16GB<p class="text-opacity">RAM</p></div></scroll-shadow>')
    source = SAMPLE.replace("Preorder", "“Prē–order”").replace("</div></div>", specs + "</div></div>", 1)
    first, last = run(0, source=source)["results"]
    assert first["specifications"] == [{"label": "Graphics Card", "value": "Example 8GB"},
                                       {"label": "RAM", "value": "16GB"}]
    assert first["availability_labels"] == [first["title"]] and not last["specifications"]
    for marker in ("Regular price", "/products/example?", "Sale price"):
        data = run(0, source=SAMPLE.replace(marker, ""))
        m = data["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and "Sample PC" in m["skipped"][0]
        assert not m["paging_complete"] and data["results"][0]["position"] == 2
    for bad in (SAMPLE.replace("$1,299.00", "$1,499.00"), SAMPLE.replace("$99.00", "<s>$99.00</s>")):
        assert run(0, source=bad)["meta"]["skipped_count"] == 1
    run(6, source=SAMPLE.replace("</html>", "<a rel='next'>Next</a></html>"))
    broken = SAMPLE.replace("$99.00", "")
    assert len(cli.parse(broken, "sample", 1)[0]) == 1
    run(6, source=broken.replace("<html>", "<html>Service unavailable"))
    run(6, source=SAMPLE.replace("sample", "a").replace("<html>", "<html>Service unavailable"), query="a")
    assert run(0, source=SAMPLE.replace("Sample Kit", "Kit\ufffd"))["meta"]["skipped_count"] == 1
    assert run(0, source=broken)["meta"]["next_page"] is None
    with patch.object(cli, "SIZE", 2):
        assert run(0, source=broken.replace("2 results", "3 results"))["meta"]["next_page"] == 2
    run(6, source=broken.replace("Regular price", ""))


def check_empty():
    empty = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_text(encoding="utf-8")
    query = "zzqxxyy"
    url = cli.SEARCH + "?type=product&q=zzqxxyy&page=1"
    for final in (cli.SEARCH, url.replace(query, "other"), url.replace("/search?", "/?"),
                  url.replace("playtech.co.nz", "example.com"),
                  url + "&q=other", url + "&filter.v.availability=1", url.replace("type=product&", "")):
        run(6, source=empty, query=query, final=final)
    run(0, source=empty, query=query, final=cli.SEARCH + "/?q=zzqxxyy&type=product")
    for flags in (["--json"], []):
        out = io.StringIO()
        with (patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", url)),
              redirect_stdout(out)):
            assert cli.main([query, *flags]) == 0, out.getvalue()[:300]
        text = out.getvalue()
        assert "no products listed" in text.lower(), text[:300]
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["retrieved_at"] and data["meta"]["source_url"]
    message = empty[empty.index("<div"):empty.index("</html>")]
    unavailable = empty.replace(message, message + "<p>Search unavailable</p>")
    run(6, source=unavailable.replace(query, "a"), query="a")
    run(0, source=empty.replace(query, "search unavailable"), query="search unavailable")
    for bad in (message + "<p>Search unavailable</p>", message + "<a href='/products/example'></a>",
                message.replace('id="ProductGridContainer"', 'data-id="ProductGridContainer"'),
                message.replace("empty-state", "unavailable"), message.replace("<p>", "<p hidden>"),
                message.replace("</div>", "", 1), "<!--" + message + "-->", message.replace(query, "other"), message + "<a rel='next'></a>",
                message.replace("<p>", "<p>Unable to load"), "<script>" + message + "</script>"):
        run(6, source=empty.replace(message, bad), query=query)
    run(6, source=SAMPLE.replace("card product-card", "other"))


if __name__ == "__main__":
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        check_cards()
        report["checks"].extend(["prices and labels", "pagination", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
