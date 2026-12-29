#!/usr/bin/env python3
"""Offline tests for monetary units, exact codes, paging and failures."""
import io
from contextlib import redirect_stdout
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, check_fixture


def cases():
    doc = check_fixture()
    with patch.object(cli, "fetch_json", return_value=doc) as fetch:
        for args in (["search", " "], ["code", " "], ["search", "sample", "--page", "0"]):
            assert cli.request(args)["error"]["code"] == 2
        fetch.assert_not_called()
        blank = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
        fetch.return_value = blank
        for flags in (["--json"], []):
            args = ["search", "sample"] + flags
            with patch.object(cli, "fetch_json", return_value=blank), redirect_stdout(io.StringIO()) as out:
                assert cli.main(args) == 0, out.getvalue()
            assert "No products listed" in out.getvalue(), out.getvalue()
            if flags:
                data = json.loads(out.getvalue())
                assert data["results"] == []
                assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert cli.request(["search", "sample", "--page", "2"])["error"]["code"] == 2
        # With no results the store clamps the previous link to page zero.
        prev = f'<{cli.URL}?page=0#038;per_page=10&#038;search=sample>; rel="prev"'
        blank["headers"]["Link"] = prev
        assert cli.request(["search", "sample", "--page", "2"])["error"]["code"] == 2
        assert cli.request(["search", "sample"])["error"]["code"] == 6
        blank["headers"]["Link"] = prev.replace("prev", "next")
        assert cli.request(["search", "sample", "--page", "2"])["error"]["code"] == 6
        del blank["headers"]["Link"]
        fetch.return_value["body"] = doc["body"]
        assert cli.request(ARGS)["error"]["code"] == 6
        page = deepcopy(doc)
        page["headers"] = {"X-WP-Total": 11, "X-WP-TotalPages": 2,
                           "Link": f'<{cli.URL}?page=1#038;per_page=10>; rel="prev"'}
        fetch.return_value = page
        more = ["search", "sample", "--page", "2", "--json"]
        assert cli.request(more)["meta"]["partial"]
        assert cli.request(ARGS)["error"]["code"] == 6
        page["headers"]["Link"] = ""
        assert cli.request(more)["error"]["code"] == 6
        for key, value in (("price", "45.00"), ("currency_code", "NZD"), ("currency_minor_unit", 3),
                           ("sale_price", "44"), ("price_range", {}), ("regular_price", "0"),
                           ("on_sale", False), ("is_in_stock", 1), ("type", "variable"), ("sku", "84-00001")):
            fetch.return_value = deepcopy(doc)
            row = fetch.return_value["body"][0]
            target = row if key in row else row["prices"]
            target[key] = value
            result = cli.request(ARGS)
            assert result["error"]["code"] == 6 and not result["results"]
        duplicate = deepcopy(doc)
        duplicate["body"].append(dict(duplicate["body"][0], id=14))
        duplicate["headers"]["X-WP-Total"] = 2
        fetch.return_value = duplicate
        assert cli.request(["search", "sample"])["error"]["code"] == 6
        fetch.return_value = {"status": 403}
        assert cli.request(ARGS)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
        error = cli.request(ARGS)["error"]
        assert error["code"] == 4 and error["retry_after"] == "15"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request(ARGS)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request(ARGS)["error"]["code"] == 5


def check_redirects():
    body = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_bytes()

    def reply(url, **options):
        path, query = url.split("?")
        reordered = "&".join(reversed(query.split("&")))
        final = path + "/?" + reordered.replace("%5B", "[").replace("%5D", "]")
        return body, "application/json", final

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
        assert cli.request(["search", "ZQXJ982734"]).get("error", {}).get("code", 0) == 0
    for target in (lambda url: url.split("?")[0], lambda url: url.replace("ZQXJ982734", "changed"),
                   lambda url: url.replace("?", "/other?")):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (body, "application/json", target(url))):
            assert cli.request(["search", "ZQXJ982734"]).get("error", {}).get("code", 0) == 6
    # A second array must not silently overwrite evidence of records.
    duplicate = body.replace(b'"body":', b'"body": [{}], "body":', 1)
    for bad in (duplicate, b"", b"<html>Maintenance</html>", json.dumps(dict(json.loads(body), error="offline")).encode()):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (bad, "application/json", url)):
            assert cli.request(["search", "ZQXJ982734"]).get("error", {}).get("code", 0) == 6


def check_search_rows():
    doc = check_fixture()
    empty = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    row = doc["body"][0]
    row["name"] = "Example&#8217;s Sample Pack"
    row["attributes"] = [{"name": "Brand", "terms": [{"name": "A &amp; B"}]},
                         {"name": "Size", "terms": [{"name": "6x330ml"}]}]
    with patch.object(cli, "fetch_json", return_value=doc) as fetch:
        result = cli.request(["search", "Example’s"])
        assert "search=Example%27s" in result["meta"]["source_url"]
        assert result["results"][0]["attributes"] == {"Brand": ["A & B"], "Size": ["6x330ml"]}
        assert cli.request(["search", "dropped"])["error"]["code"] == 6
        assert cli.request(["search", " ’ "])["error"]["code"] == 2
        fetch.side_effect = [empty, doc]
        found = cli.request(["search", "Sāmple–Pack"])
        assert "search=sample+pack" in found["meta"]["source_url"] and found["meta"]["returned"] == 1
        fetch.side_effect = [dict(empty, error="offline")]
        assert cli.request(["search", "Sāmple–Pack"])["error"]["code"] == 6
    doc["headers"]["X-WP-Total"] = 2
    bad = dict(row, id=14, sku="0001", name="Sample Two", prices=None)
    malformed = (1, {}, [{"name": "Brand", "terms": [{"name": "  "}]}],
                 [{"name": "Size", "terms": [{"name": "6x&#xfffd;ml"}]}])
    for other in (bad, dict(bad, id=None), None,
                  *(dict(bad, attributes=value, prices=row["prices"]) for value in malformed)):
        doc["body"] = [row, other]
        with patch.object(cli, "fetch_json", return_value=doc):
            info = cli.request(["search", "sample"])["meta"]
            assert info["partial"] and info["total"] == 2 and info["returned"] == info["skipped_count"] == 1
            assert info["skipped"][0]["label"] == ("Sample Two" if other else "Listing 2")
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main(["search", "sample"]) == 0
            assert "Skipped 1" in out.getvalue() and "Size 6x330ml" in out.getvalue()
    doc["body"] = [row, dict(row, id=14, sku="0001"), dict(row, id=15, sku="0001")]
    doc["headers"]["X-WP-Total"] = 3
    with patch.object(cli, "fetch_json", return_value=doc):
        assert cli.request(["search", "sample"])["meta"]["skipped_count"] == 2


if __name__ == "__main__":
    check_search_rows()
    check_redirects()
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("sale_prices_pages_and_errors")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
