#!/usr/bin/env python3
"""Offline tests for monetary units, specials, paging and failures."""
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
        for args in (["search", " "], ["specials", "--page", "0"]):
            assert cli.request(args)["error"]["code"] == 2
        fetch.assert_not_called()
        fetch.return_value = {"status": 200, "body": [], "headers": {"X-WP-Total": 0, "X-WP-TotalPages": 0}}
        assert cli.request(ARGS)["results"] == []
        unpriced = deepcopy(doc)
        unpriced["body"][0]["on_sale"] = False
        unpriced["body"][0]["prices"].update(price="0", regular_price="0", sale_price="0")
        fetch.return_value = unpriced
        zero_res = cli.request(["search", "sultana", "--json"])
        assert "error" not in zero_res and zero_res["results"][0]["price_aud"] is None
        assert zero_res["results"][0]["regular_price_aud"] is None and zero_res["results"][0]["price_note"]
        page = deepcopy(doc)
        page["headers"] = {"X-WP-Total": 11, "X-WP-TotalPages": 2,
                           "Link": f'<{cli.URL}?page=1#038;per_page=10&#038;on_sale=true>; rel="prev"'}
        fetch.return_value = page
        more = ARGS + ["--page", "2"]
        assert cli.request(more)["meta"]["partial"]
        assert cli.request(ARGS)["error"]["code"] == 6
        valid = page["headers"]["Link"]
        for extra in ("search=banana", "order=desc", "orderby=price"):
            page["headers"]["Link"] = valid.replace(">", "&#038;" + extra + ">")
            assert cli.request(more)["error"]["code"] == 6
        page["headers"]["Link"] = valid.replace(">", "&#038;search=each>")
        assert cli.request(["search", "each", "--page", "2"])["error"]["code"] == 6
        page["headers"]["Link"] = valid
        page["headers"]["Link"] = page["headers"]["Link"].replace("&#038;on_sale=true", "")
        assert cli.request(more)["error"]["code"] == 6
        assert cli.request(["search", "each", "--page", "2"])["error"]["code"] == 6
        page["headers"]["Link"] = ""
        assert cli.request(more)["error"]["code"] == 6
        for key, value in (("price", "45.00"), ("currency_code", "NZD"), ("currency_minor_unit", 3),
                           ("sale_price", "44"), ("price_range", {}), ("regular_price", "0"),
                           ("on_sale", False), ("is_in_stock", 1), ("type", "variable")):
            fetch.return_value = deepcopy(doc)
            row = fetch.return_value["body"][0]
            target = row if key in row else row["prices"]
            target[key] = value
            result = cli.request(ARGS)
            assert result["error"]["code"] == 6 and not result["results"]
        fetch.return_value = {"status": 403}
        assert cli.request(ARGS)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
        error = cli.request(ARGS)["error"]
        assert error["code"] == 4 and error["retry_after"] == "15"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request(ARGS)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request(ARGS)["error"]["code"] == 5


def check_empty():
    import io
    from contextlib import redirect_stdout
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(json.dumps(empty).encode(), "application/json", cli.URL)):
        assert cli.request(["search", "zzzxqnomatch789"])["error"]["code"] == 6
        assert cli.request(["specials"])["error"]["code"] == 6
    for bad in (dict(empty, error="maintenance"), dict(empty, headers=dict(empty["headers"], Link="next")),
                dict(empty, headers={"X-WP-Total": 1, "X-WP-TotalPages": 1})):
        with patch.object(cli, "fetch_json", return_value=bad):
            assert cli.request(ARGS)["error"]["code"] == 6
    for header in ("x-wp-total", "X-WP-TOTALPAGES"):
        conflict = dict(empty, headers={**empty["headers"], header: 3})
        with patch.object(cli, "fetch_json", return_value=conflict):
            assert cli.request(ARGS)["error"]["code"] == 6
    for flags in (["--json"], []):
        args = ["search", "zzzxqnomatch789"] + flags
        with patch.object(cli, "fetch_json", return_value=empty), redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        assert "Page 1 of 0" not in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


def check_product_details():
    from contextlib import redirect_stdout
    import io

    doc = check_fixture()
    row = doc["body"][0]
    row.update(short_description="<p>Fruit &amp; nuts</p>", is_purchasable=False, is_in_stock=True)
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    with patch.object(cli, "fetch_json") as fetch:
        def compact(url, **options):
            params = cli.parse_qs(cli.urlsplit(url).query)
            page = int(params["page"][0])
            if params["search"] == ["-each"]:
                return empty if page == 1 else dict(empty, headers=dict(empty["headers"], Link="prev"))
            assert params["search"] == ["- each"]
            n, rel = (2, "next") if page == 1 else (1, "prev")
            link = f'<{cli.URL}?page={n}#038;per_page=10&#038;search=-+each>; rel="{rel}"'
            body = [dict(row, id=i) for i in range(1, 11)] if page == 1 else [row]
            return dict(doc, body=body, headers={"X-WP-Total": 11, "X-WP-TotalPages": 2, "Link": link})

        fetch.side_effect = compact
        for page in ("1", "2"):
            result = cli.request(["search", "–each", "--page", page])
            assert result["meta"]["page"] == int(page) and result["meta"]["total"] == 11
        fetch.reset_mock(side_effect=True)
        assert cli.request(["search", " ’— "])["error"]["code"] == 2
        fetch.assert_not_called()
        for term in ("“sāmple – each”", "sample each", "sample-each"):
            fetch.side_effect = [doc] if "–" in term else [empty, doc]
            result = cli.request(["search", term])
            assert "search=sample+-+each" in result["meta"]["source_url"]
            item, = result["results"]
            assert item["is_purchasable"] is False and item["listed_in_stock"] is True
            assert item["short_description"] == "Fruit & nuts"
        fetch.side_effect = [dict(empty, status=503)]
        assert cli.request(["search", "sample each"])["error"]["code"] == 5
        fetch.side_effect = None
        fetch.return_value = doc
        doc["headers"]["X-WP-Total"] = 4
        doc["body"] += [dict(row, id=14, name="Bad &amp; price", prices={}), None, dict(row, id=13)]
        data = cli.request(ARGS)
        meta = data["meta"]
        assert meta["partial"] and meta["total"] == 4 and meta["returned"] == 1
        assert meta["skipped_count"] == 3 and "Bad & price" in meta["skipped"][0]
        assert "row 3" in meta["warning"] and "Skipped 3" in meta["warning"]
        with redirect_stdout(io.StringIO()) as output:
            assert not cli.main(["specials"])
        assert "Fruit & nuts" in output.getvalue() and "purchasable False" in output.getvalue()
        doc["body"][2] = {"id": 15}
        assert "product 15" in cli.request(ARGS)["meta"]["skipped"][1]
        doc["body"][0] = dict(row, is_purchasable=1)
        doc["body"][-1] = None
        assert cli.request(ARGS)["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    check_product_details()
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("sale_prices_pages_and_errors")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
