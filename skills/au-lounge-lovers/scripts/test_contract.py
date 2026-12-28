#!/usr/bin/env python3
"""Offline Lounge Lovers checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli, "fetch_text", return_value=PAGE) as fetch:
        for args in ([""], ["../" + ITEM], ["https://example.org/" + ITEM], ["cart"], [ITEM, "--page", "0"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("another", "--page", "2")[0] == 6
        assert run(ITEM)[0] == 6
        for key in ("</html>", "Current price", "product-card-light-title", ">$999<", "</article>",
                    "PRICE APPLIED AT CHECKOUT", "19-20", "?page=1", "canonical"):
            fetch.return_value = PAGE.replace(key, "changed", 1)
            code, doc = run(ITEM, "--page", "2")
            if key in ("Current price", "product-card-light-title", ">$999<", "PRICE APPLIED AT CHECKOUT"):
                assert not code and doc["meta"]["skipped_count"] == 1 and len(doc["results"]) == 1, key
            else:
                assert code == 6, key
        fetch.return_value = PAGE.replace("NOW $799 PRICE APPLIED AT CHECKOUT", "")
        code, doc = run(ITEM, "--page", "2")
        assert code == 0 and doc["results"][1]["advertised_checkout_aud"] is None
        fetch.return_value = PAGE.replace("</html>", "<a rel='next' href='?page=3'>Next</a></html>")
        assert run(ITEM, "--page", "2")[0] == 6
        for previous in ("/sofa-beds?page=1", cli.ROOT + ITEM + "?page=1"):
            fetch.return_value = PAGE.replace("?page=1", previous)
            assert run(ITEM, "--page", "2")[0] == 0
        for wrong in ("https://example.org/sofa-beds?page=1", "?page=1&amp;page=2", "?page=1&amp;sort=price"):
            fetch.return_value = PAGE.replace("?page=1", wrong)
            assert run(ITEM, "--page", "2")[0] == 6
        for path in ("/sofa-beds?page=3", "?page=4", "?offset=36"):
            fetch.return_value = PAGE.replace("</html>", f'<a href="{path}">More</a></html>')
            assert run(ITEM, "--page", "2")[0] == 6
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


def check_empty():
    blank = PAGE.split("<article>")[0] + "<div>Showing 0-0 of 0</div></html>"
    with patch.object(cli, "fetch_text", return_value=blank) as fetch:
        code, result = run(ITEM)
        assert not code and result["results"] == [] and "None listed" in result["meta"]["note"]
        for marker in ("Service unavailable", "Maintenance", "<link rel=next>", "Internal Server Error",
                       "<a href='?page=2'>Next</a>", '<div class="product-card">', "<article>"):
            fetch.return_value = blank.replace("</html>", marker + "</html>")
            assert run(ITEM)[0] == 6


def check_redirects():
    url = cli.ROOT + ITEM + "?page=2"
    equivalent = url.replace("?page=2", "/?page=%32")
    body = PAGE.replace(cli.ROOT + ITEM, cli.ROOT + ITEM + "/")
    for final, code in ((equivalent, 0), (cli.ROOT + ITEM, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", final)):
            assert run(ITEM, "--page", "2")[0] == code


def category_checks():
    with patch.object(cli, "fetch_text", return_value=PAGE) as fetch:
        for path in ("“Sōfa–Beds”", "Sofa Beds", "/sofa-beds/", cli.ROOT + ITEM + "/"):
            assert run(path, "--page", "2")[0] == 0
            assert fetch.call_args.args[0] == cli.ROOT + ITEM + "?page=2"
        url = cli.ROOT + ITEM + "?page=2"
        assert run(url)[1]["meta"]["page"] == 2
        fetch.reset_mock()
        assert run(url, "--page", "1", "--page", "2")[0] == 2
        assert run(ITEM, "--page=1", "--page=2")[0] == 2
        for args in ((url, "--page", "1"), (url + "&page=3",), (ITEM + "?sort=price",),
                     ("//evil.example",), ("“Chēckout”",), (ITEM + "?page=0",)):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.return_value = PAGE.replace("Current price", "Incorrect price")
        partial = run(ITEM, "--page", "2")[1]
        assert "Kipp 3 Seat Queen" in partial["meta"]["skipped"][0]
        offer = "EXTRA 10% OFF APPLIED"
        fetch.return_value = PAGE.replace("$1,999</span></div>", "$1,999</span><span>" + offer + "</span></div>")
        rows = run(ITEM, "--page", "2")[1]["results"]
        assert rows[0]["offer_label"] == offer and rows[0]["displayed_aud"] == 999
        assert rows[1]["offer_label"] == "NOW $799 PRICE APPLIED AT CHECKOUT"
        fetch.return_value = PAGE.replace("<span>NOW $799 PRICE APPLIED AT CHECKOUT</span>", "")
        rows = run(ITEM, "--page", "2")[1]["results"]
        assert all(row["offer_label"] is None for row in rows)
        for wrapper in ("<del>{}</del>", "<span hidden>{}</span>", '<span class="line-through">{}</span>'):
            label = "NOW $799 PRICE APPLIED AT CHECKOUT"
            fetch.return_value = PAGE.replace(label, wrapper.format(label))
            code, result = run(url)
            assert code == 0 and result["meta"]["skipped_count"] == 1, wrapper
            assert result["results"][0]["displayed_aud"] == 999
            assert "Kipp 1.5 Seat" in result["meta"]["skipped"][0]
        for amount, skipped in (("$999", 1), ("$1,999", 0)):
            fetch.return_value = PAGE.replace(f'>{amount}</span>', f' class="line-through">{amount}</span>')
            assert run(url)[1]["meta"]["skipped_count"] == skipped
        fetch.return_value = PAGE.replace('>$1,999</span>', '><del>$1,999</del></span>')
        assert run(url)[1]["meta"]["skipped_count"] == 0


if __name__ == "__main__":
    category_checks()
    check_redirects()
    check_empty()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["sale prices", "page ranges", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
