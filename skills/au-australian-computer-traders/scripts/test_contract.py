#!/usr/bin/env python3
"""Offline Australian Computer Traders refurbished laptops checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def card_checks():
    specs = ('<ul class="text-start tw-list-disc"><li class="text-muted">Example CPU</li>'
             '<li>16 GB RAM</li><li>Video &amp; Graphics</li><li>Example OS</li></ul>')
    page = PAGE.replace("</article>", specs + "</article>").replace('data-name=', 'data-currency="AUD" data-name=')
    with patch.object(cli, "fetch_text", return_value=page) as fetch:
        code, doc = run("“Dēll–Laptops”")
        assert code == 0 and doc["meta"]["category"] == ITEM and not doc["meta"]["partial"]
        assert doc["results"][0]["specifications"] == ["Example CPU", "16 GB RAM", "Video & Graphics", "Example OS"]
        assert cli.category_name("Laptops Under $500") == "under500"
        assert cli.category_name("under–$1000") == "under1000"
        assert cli.category_name("Apple MacBooks") == "apple"
        for css, span in (
            ("", '<span style="text-decoration: line-through">$1,130.00</span>'),
            ("<style>article .retired {text-decoration-line: line-through}</style>",
             '<span class="retired">$1,130.00</span>'),
        ):
            fetch.return_value = css + page.replace("<span>$1,130.00</span>", span)
            assert run(ITEM)[0] == 6
        extra = "<article" + page.split("<article")[1].split("</html>")[0]
        extra = extra.replace("SKU-1-B", "SKU-2-B").replace("sample~11", "sample~12")
        two = page.replace(">1</strong>", ">2</strong>")
        for marker in ('data-cart-sku', 'Grade B', 'AUD', '1130', 'data-name', 'Product thumbnail', 'Notebook'):
            broken = extra.replace(marker, "changed" if marker != "Notebook" else "\ufffd")
            fetch.return_value = two.replace("</html>", broken + "</html>")
            code, partial = run(ITEM)
            meta = partial["meta"]
            assert not code and partial["results"] == doc["results"], marker
            assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 2 and meta["returned"] == 1
            skipped, = meta["skipped"]
            assert skipped["row"] == 2 and (skipped["sku"] == "SKU-2-B" or skipped["title"].startswith("Notebook"))
        three = two.replace(">2</strong>", ">3</strong>")
        fetch.return_value = three.replace("</html>", extra * 2 + "</html>")
        code, partial = run(ITEM)
        assert not code and partial["meta"]["skipped_count"] == 2 and partial["results"] == doc["results"]
        with redirect_stdout(StringIO()) as output:
            assert cli.main([ITEM]) == 0
            assert all(text in output.getvalue() for text in ("Example CPU", "Skipped 2", "SKU-2-B"))
        same_url = extra.replace("SKU-2-B", "SKU-3-B")
        same_sku = extra.replace("sample~12", "sample~13")
        for duplicate in (same_url, same_sku, same_url.replace('"', "'"), same_sku.replace('"', "'")):
            damaged = duplicate.replace("Grade B", "unknown")
            fetch.return_value = three.replace("</html>", extra + damaged + "</html>")
            code, result = run(ITEM)
            assert code == 0 and result["results"] == doc["results"]
            assert sorted(s["row"] for s in result["meta"]["skipped"]) == [2, 3]
        for currency in ("data-currency='USD'", 'DATA-CURRENCY = "NZD"', "data-currency=USD"):
            fetch.return_value = page.replace('data-currency="AUD"', currency)
            assert run(ITEM)[0] == 6
        fetch.return_value = page.replace(">1</strong>", ">0</strong>")
        assert run(ITEM)[0] == 6


def hostile_checks():
    url = cli.ROOT + cli.CATEGORIES[ITEM]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "", url.rstrip("/"))):
        assert run(ITEM)[0] == 0
        assert run(ITEM, "--page", "2")[0] == 6
    with patch.object(cli, "fetch_text", return_value=PAGE) as fetch:
        for args in ([""], ["../" + ITEM], ["unknown"], [ITEM, "--page", "0"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("apple")[0] == 6 and run(ITEM, "--page", "2")[0] == 2
        fetch.return_value = PAGE.replace("<span>$1,130.00</span>", "<del>$1,130.00</del>")
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("WAS $1,394.00", "<s>WAS $1,394.00</s>")
        assert run(ITEM)[0] == 0
        for key in ("</html>", "Grade B", "data-name", "data-cart-sku", "sample~11", "1130", "1,130.00", "Products"):
            fetch.return_value = PAGE.replace(key, "changed", 1)
            assert run(ITEM)[0] == 6, key
        two = PAGE.replace(">1</strong>", ">2</strong>")
        fetch.return_value = two
        assert run(ITEM)[0] == 6
        fetch.return_value = two.replace("</html>", "<article" + PAGE.split("<article")[1])
        assert run(ITEM)[0] == 6
        nav = '<nav aria-label="Page navigation"><a aria-label="Current page">2</a></nav>'
        fetch.return_value = PAGE.replace(">1</strong>", ">25</strong>").replace("</html>", nav + "</html>")
        assert run(ITEM)[0] == 6
        code, doc = run(ITEM, "--page", "2")
        assert not code and doc["meta"]["total"] == 25 and doc["meta"]["next_page"] is None
        fetch.return_value = fetch.return_value.replace(">25</strong>", ">26</strong>")
        assert run(ITEM, "--page", "2")[0] == 6
        fetch.return_value = PAGE.replace("Products&nbsp;", "Product&nbsp;")
        assert run(ITEM)[0] == 0
        empty = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_text()
        marker = empty[empty.index('<div class="empty-cat'):empty.index("</div>") + 6]
        fetch.return_value = empty
        code, doc = run(ITEM)
        assert not code and doc["results"] == [] and "No listings" in doc["meta"]["note"]
        with redirect_stdout(StringIO()) as out:
            assert cli.main([ITEM]) == 0 and "No listings" in out.getvalue()
        code, doc = run(ITEM, "--page", "2")
        assert code == 2 and "requested page" in doc["error"]["message"], "empty category template"
        for bad in (empty.replace("Dell Laptops", "HP Laptops"), empty.replace(marker, "<!--" + marker + "-->"),
                    empty.replace(marker, "<template>" + marker + "</template>"),
                    empty.replace("</html>", "<a rel='next'>Next</a></html>"),
                    empty.replace("</html>", "Unavailable</html>"), empty.replace("empty-cat", "other"), empty.replace("currently", "later"),
                    PAGE.replace("</html>", marker + "</html>"), empty.replace("dell-laptops", "hp-laptops")):
            fetch.return_value = bad
            assert run(ITEM, "--page", "2")[0] == 6
            assert run(ITEM)[0] == 6
        fetch.return_value = ""
        assert run(ITEM)[0] == 6
        fetch.side_effect = cli.nzfetch.FetchError("not found")
        fetch.side_effect.status = 404
        assert run(ITEM)[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run(ITEM)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(ITEM)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(ITEM)[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        card_checks()
        result["checks"].extend(["laptop price and grade", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
