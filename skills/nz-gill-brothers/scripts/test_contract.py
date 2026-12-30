#!/usr/bin/env python3
"""Check displayed prices, conflicting offers and stock flags offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    source = (ROOT / "tests/fixtures/prices.html").read_text(encoding="utf-8")

    def run(args=(), code=0, *, skipped=None, page=source):
        output = io.StringIO()
        with patch.object(cli, "fetch_text", side_effect=[page]), redirect_stdout(output):
            actual = cli.main([*args, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        info = data["meta"]
        assert info["source_url"] == cli.SOURCE and info["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert info["total"] == len(data["results"]) and info["listed"] == 2
        assert info["partial"] == bool(skipped) and info["paging_complete"] == (not skipped)
        if skipped:
            assert info["skipped_count"] == 1 and skipped in info["skipped"][0]
        assert info["latest_data"] is None and info["currency"] == "NZD"
        return data["results"]

    greens, fruit = run()
    assert run(["--stock", "in", "--sale"]) == [greens]
    assert greens["price_nzd"] == "1.99" and greens["previous_nzd"] == "2.99"
    assert greens["unit"] == "per bunch" and not greens["issues"]
    assert run(["FRUIT", "--stock", "out"]) == [fruit] and not fruit["in_stock"]
    assert fruit["unit"] is None and fruit["issues"] and fruit["price_nzd"] == "7.99"
    described = source.replace("</a>", "</a><div class='product_description'>Test’s new-potatoes</div>", 1)
    row, = run(["tests new–pōtatoes"], page=described)
    assert row["description"] == "Test’s new-potatoes" and row["name"] == greens["name"]
    wrong_title = source.replace(">Example greens</a>", ">Example greens 3 for $6</a>")
    assert run(page=wrong_title, skipped="listing #1") == [fruit]
    duplicate = described.replace("</a>", "</a><div class='product_description'>Other</div>", 1)
    run(["potatoes"], 6, page=duplicate)
    onions = source.replace("Test fruit", "Onions 5 kg").replace("Per kg /g", "PER KG /kg")
    row, = run(["onions"], page=onions)
    assert row["unit"] is None and "weight" in row["issues"][0] and row["price_nzd"] == "7.99"
    assert run(["onions"], page=onions.replace("PER KG /kg", "per bag"))[0]["unit"] == "per bag"
    for old, new in (("Test fruit", "Test fruit 3 for $6"), ("Test fruit", "Test fruit 3 for $ 6"),
                     ("$7.99", "0.00")):
        conflict = run(["fruit"], page=source.replace(old, new))[0]
        assert conflict["price_nzd"] is None and "disagree" in conflict["issues"][0]
    for args in (["--stock", "unknown"], ["unknown"], [" "], ["fruit", "--sale"]):
        run(args, 2)
    for old, new in (("out of 2", "out of 3"), ("out of 1", "out of 2"), ("Price", "Unit"),
                     ("</html>", ""), ("<tbody>", "<tbody></tr>"), ("</tbody>", "<tr></tbody>")):
        run(code=6, page=source.replace(old, new, 1))
    run(code=6, page=source.replace("product/test-fruit/", "product/example-greens/"))
    for old, new in (("wpt_price", "changed"), ("stock_status_instock", "stock_status_maybe"),
                     ("stock_status_instock", ""), ("per bunch", "per b\ufffdnch"),
                     ("Current price is: &#036;1.99", "Current price is: &#036;4.99"),
                     ("data-quantity=\"1\"", 'data-quantity="2"'), ("product/test-fruit", "product/other")):
        skipped = "listing #2 (Test fruit)" if old == "product/test-fruit" else "listing #1 (Example greens)"
        assert run(page=source.replace(old, new, 1), skipped=skipped) == ([greens] if "#2" in skipped else [fruit])
    run(code=6, page=source.replace("wpt_price", "changed"))
    broken = described.replace("stock_status_outofstock", "stock_status_maybe")
    assert "Skipped 1" in run(["fruit"], 6, page=broken)["message"]
    with patch.object(cli, "fetch_text", return_value=broken), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Partial, skipped 1" in out.getvalue() and "Test’s new-potatoes" in out.getvalue()
    run(code=6, page="")
    run(code=4, page=cli.nzfetch.Blocked("challenge"))
    run(code=5, page=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"


def check_empty_listing():
    import re
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/prices.html").read_text()
    empty = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", page, flags=re.S)
    empty = empty.replace("1 - 2 out of 2", "0 - 0 out of 0")

    def invoke(source, options):
        output = io.StringIO()
        with patch.object(cli, "fetch_text", return_value=source), redirect_stdout(output):
            code = cli.main([] + options)
        return code, output.getvalue()

    code, raw = invoke(empty, ["--json"])
    assert code == 0 and not json.loads(raw)["results"] and "No products listed" in raw
    assert "No products listed" in invoke(empty, [])[1]
    for marker in ('<a href="?page=2">2</a>', '<a href="/product/greens/">Greens</a>'):
        assert invoke(empty.replace("</html>", marker + "</html>"), ["--json"])[0] == 6
    assert invoke(page.replace("<tr", "<item"), ["--json"])[0] == 6
    assert invoke(empty.replace("<tbody>", "<tbody>unable to load"), ["--json"])[0] == 6
    assert invoke(empty.replace("</html>", "<a rel='next'></a></html>"), ["--json"])[0] == 6
    assert invoke(empty.replace("0 out of 0", "0 out of 2"), ["--json"])[0] == 6


def check_redirects():
    url = cli.SOURCE
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', "", url.rstrip("/"))):
        assert cli.fetch_text(url, allowed_hosts={cli.HOST}, timeout=15) == '{}'
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', "", url + "/other")):
        error = cli.lookup([])["error"]
        assert error["code"] == 6 and "Redirect" in error["message"]


if __name__ == "__main__":
    check_redirects()
    check_empty_listing()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("produce_prices")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
