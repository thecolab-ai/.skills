#!/usr/bin/env python3
"""Offline Electrolux Australia accessory model lists checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli, "fetch_page", return_value=PAGE) as fetch:
        for args in ([""], ["../" + ITEM], ["https://example.org/" + ITEM], [ITEM, "--page", "2"],
                     [ITEM, "--model", "??"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run(ITEM, "--model", "AB")[0] == 2
        assert run(ITEM.replace("test1", "test2"))[0] == 6
        for key in ("</html>", "TEST1", "compatibleProducts", "Compatible Products", "__item", " Model ", "specifications"):
            fetch.return_value = PAGE.replace(key, "changed", 1)
            assert run(ITEM, "--model", "ABC-X")[0] == 6, key
        fetch.return_value = PAGE.replace("abc-x", "abc").replace("ABC-X", "ABC")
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


def check_models():
    with patch.object(cli, "fetch_page", return_value=PAGE) as fetch:
        code, doc = run("/" + ITEM.upper(), "--model", " “Ābc–X” ")
        assert code == 0 and [r["model"] for r in doc["results"]] == ["ABC-X"]
        fetch.assert_called_once_with(cli.ROOT + ITEM)
        assert run(ITEM, "--model", "ABCX")[0] == 2
        assert run(ITEM, "--model", "‘’")[0] == 2
        fetch.return_value = '<div class="compatible-products-item__model">OTHER</div>' + PAGE
        assert run(ITEM, "--model", "OTHER")[0] == 6
        fetch.return_value = PAGE.replace("ABC-X", "ABC&#8209;X")
        assert run(ITEM, "--model", "abc-x")[1]["results"][0]["model"] == "ABC‑X"
        for key in ("__name", "__model", "/abc/"):
            fetch.return_value = PAGE.replace(key, "changed", 1)
            code, doc = run(ITEM, "--model", "ABC-X")
            assert code == 0 and doc["results"][0]["model"] == "ABC-X", key
            meta = doc["meta"]
            assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 2
            assert "row 1" in meta["issues"][0]
            assert run(ITEM, "--model", "ABC")[0] == 6
            assert run(ITEM, "--model", "OTHER")[0] == 6
        assert "ABC" in meta["issues"][0]
        start = PAGE.index('<div class="compatible-products__item')
        end = PAGE.index('<div class="compatible-products__item', start+1)
        fetch.return_value = PAGE[:start] + "<!--" + PAGE[start:end] + "-->" + PAGE[end:]
        assert run(ITEM, "--model", "ABC")[0] == 2
        assert run(ITEM)[1]["meta"]["total"] == 1
        fetch.return_value = PAGE.replace("abc-x", "abc--x").replace("ABC-X", "ABC--X")
        assert run(ITEM, "--model", "ABC--X")[0] == 0
        fetch.return_value = PAGE.replace("abc-x", "abc2").replace("ABC-X", "ABC2")
        assert run(ITEM, "--model", "ABC²")[0] == 2
        assert run(ITEM, "--model", "A'BC")[0] == 2
        assert run(ITEM, "--model", "A\u00adBC")[0] == 2
        # A conflicting second link for the same published code is ambiguous.
        fetch.return_value = PAGE.replace("ABC-X", "ABC")
        assert run(ITEM, "--model", "ABC")[0] == 6
        fetch.return_value = PAGE[:start] + PAGE[start:end]*2 + PAGE[end:]
        code, doc = run(ITEM)
        assert not code and doc["meta"]["skipped_count"] == 2
        assert [r["model"] for r in doc["results"]] == ["ABC-X"]


def check_empty():
    with patch.object(cli, "fetch_page", return_value='<a href="?page=2" rel="nofollow NEXT">More</a>' + PAGE):
        assert run(ITEM)[0] == 6
    with patch.object(cli, "fetch_page", return_value='<div data-rel="next"></div>' + PAGE):
        assert run(ITEM)[0] == 0
    empty = PAGE[:PAGE.index('<div class="compatible-products__item')] + PAGE[PAGE.index('</div><div data-id="specifications"'):]
    with patch.object(cli, "fetch_page", return_value=empty):
        assert run(ITEM, "--model", "ABC")[0] == 6
    for bad in ('<link rel="next">' + PAGE, PAGE.replace("compatible-products__item", "other"),
                empty.replace(" Model ", " Model unavailable "),
                empty.replace(" Model ", " Model <a rel='next'>Next</a>")):
        with patch.object(cli, "fetch_page", return_value=bad):
            assert run(ITEM)[0] == 6


def check_redirects():
    url = cli.ROOT + ITEM
    alternate = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"sample", "text/plain", alternate)
        assert cli.fetch_page(url) == "sample"
        for final in (url + "/other", url + "?page=2"):
            fetch.return_value = (b"sample", "text/plain", final)
            try:
                cli.fetch_page(url)
            except ValueError as exc:
                assert "Redirect" in str(exc)
            else:
                raise AssertionError("Accepted a different source")


if __name__ == "__main__":
    check_models()
    check_redirects()
    check_empty()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["accessory model lists", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
