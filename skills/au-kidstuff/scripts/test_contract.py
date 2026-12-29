#!/usr/bin/env python3
"""Exercise the CLI without any live requests."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture, fixture

ROOT = Path(__file__).resolve().parents[1]


def run(args, responses, code):
    output = StringIO()
    with patch.object(cli, "fetch", side_effect=responses), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z")
    assert result["meta"]["source_url"].startswith(cli.BASE + "/")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    sample = fixture()
    search = ["search", "shell"]
    product = ["product", "sample-shell"]
    assert run(search, [sample["search"]], 0)["meta"]["paging_complete"] is False
    result = run(product, [sample["detail"], sample["ajax"]], 0)
    assert result["meta"]["latest_data"] is None and result["results"][0]["updated_at"] is None
    assert result["meta"]["total"] == 2
    for code in ("TEST/M", "0012345678905"):
        exact = run(product + ["--code", code], [sample["detail"], sample["ajax"]], 0)
        assert exact["meta"]["variants_checked"] == 2 and exact["meta"]["total"] == 1
        assert exact["results"][0]["sku"] == "TEST/M"
    for code in ("test/m", "12345678905", "wrong"):
        run(product + ["--code", code], [sample["detail"], sample["ajax"]], 2)
    run(product + ["--code", " "], [], 2)
    run(["product", "../wrong"], [], 2)
    run(["product", "bad?query"], [], 2)
    tm_handle = "monster-jam\u2122-sparkle-smash\u2122-pull-back"
    tm_search = deepcopy(sample["search"])
    tm_search["resources"]["results"]["products"][0]["handle"] = tm_handle
    tm_search_out = run(search, [tm_search], 0)
    assert tm_search_out["results"][0]["handle"] == tm_handle
    assert "%E2%84%A2" in tm_search_out["results"][0]["url"]
    tm_detail = deepcopy(sample["detail"])
    tm_detail["product"]["handle"] = tm_handle
    tm_ajax = deepcopy(sample["ajax"])
    tm_ajax["handle"] = tm_handle
    with patch.object(cli, "fetch", side_effect=[tm_detail, tm_ajax]) as mocked, redirect_stdout(StringIO()) as out:
        assert cli.main(["product", tm_handle, "--json"]) == 0
    assert "%E2%84%A2" in mocked.call_args_list[0].args[0]
    assert "%E2%84%A2" in mocked.call_args_list[1].args[0]
    assert "%E2%84%A2" in json.loads(out.getvalue())["results"][0]["url"]
    run(["search", " "], [], 2)
    run(["search", "test", "--page", "2"], [], 2)
    run(search, [{}], 6)
    run(product, [cli.nzfetch.UnexpectedReply("HTTP 404")], 6)
    run(product, [sample["detail"], cli.nzfetch.FetchError("timeout")], 5)
    run(search, [cli.nzfetch.Blocked("blocked")], 4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
    assert run(search, [limited], 4)["error"]["retry_after"] == "20"
    for field, value in (("price", 9996), ("available", "false"), ("title", None), ("barcode", "999"), ("sku", "different")):
        bad = deepcopy(sample["ajax"])
        bad["variants"][0][field] = value
        partial = run(product, [sample["detail"], bad], 0)
        assert partial["meta"]["skipped"] == ["TEST/L"] and partial["meta"]["partial"]
        assert partial["results"] == result["results"][:1]
        run(product + ["--code", "TEST/L"], [sample["detail"], bad], 6)
    bad = deepcopy(sample["ajax"])
    bad["variants"][0]["id"] = 22
    run(product, [sample["detail"], bad], 6)
    for field, value in (("price_currency", "NZD"), ("price", "99")):
        bad = deepcopy(sample["detail"])
        bad["product"]["variants"][0][field] = value
        partial = run(product, [bad, sample["ajax"]], 0)
        assert partial["meta"]["skipped"] == ["TEST/M"] and partial["meta"]["skipped_count"] == 1
        assert partial["results"] == result["results"][1:]
    sample["ajax"]["variants"].pop()
    partial = run(product, [sample["detail"], sample["ajax"]], 0)
    assert partial["results"] == result["results"][1:] and not partial["meta"]["paging_complete"]


def check_answers():
    sample = fixture()
    items = sample["search"]["resources"]["results"]["products"]
    items[0]["vendor"] = "Example"
    items.append(dict(items[0], title="Bad price", handle="bad", price_min="unknown"))
    sample["detail"]["product"]["vendor"] = "Example"
    doc = run(["product", "sample-shell"], [sample["detail"], sample["ajax"]], 0)
    assert doc["results"][0]["vendor"] == "Example"
    sample["ajax"]["variants"].append(dict(id=24, sku="TEST/S"))
    doc = run(["product", "sample-shell"], [sample["detail"], sample["ajax"]], 0)
    assert doc["meta"]["skipped"] == ["TEST/S"] and doc["meta"]["returned"] == 2
    empty = {"resources": {"results": {"products": []}}}
    doc = run(["search", "“Sāmple–shell”"], [empty, sample["search"]], 0)
    assert "q=sample+shell&" in doc["meta"]["source_url"]
    assert doc["results"][0]["vendor"] == "Example"
    assert doc["meta"]["skipped"] == ["Bad price"] and doc["meta"]["skipped_count"] == 1
    with patch.object(cli, "fetch", return_value=sample["search"]), redirect_stdout(StringIO()) as out:
        assert cli.main(["search", "shell"]) == 0
    assert "Vendor Example" in out.getvalue() and "Skipped 1 • Bad price" in out.getvalue()
    items.pop(0)
    run(["search", "shell"], [sample["search"]], 6)
    run(["search", "’—"], [], 2)
    sample = fixture()
    items = sample["search"]["resources"]["results"]["products"]
    items.append(dict(items[0], price_min="1.00", available=False))
    run(["search", "shell"], [sample["search"]], 6)
    items.append(dict(items[0], handle="other-shell", title="Other shell"))
    doc = run(["search", "shell"], [sample["search"]], 0)
    assert [r["handle"] for r in doc["results"]] == ["other-shell"]
    assert doc["meta"]["skipped_count"] == 2
    for extra in ({"errors": ["offline"]}, {"next": 2}):
        run(["product", "sample-shell"], [dict(sample["detail"], **extra), sample["ajax"]], 6)
        run(["product", "sample-shell"], [sample["detail"], dict(sample["ajax"], **extra)], 6)


def check_empty_listing():
    import io
    empty = json.loads((ROOT / "tests/fixtures/empty.json").read_text())

    def invoke(source, options):
        output = io.StringIO()
        with patch.object(cli, "fetch", return_value=source), redirect_stdout(output):
            code = cli.main(['search', 'shell'] + options)
        return code, output.getvalue()

    code, raw = invoke(empty, ["--json"])
    assert code == 0, raw
    data = json.loads(raw)
    assert data["results"] == [] and "No suggestions listed" in raw
    code, text = invoke(empty, [])
    assert code == 0 and "No suggestions listed" in text
    assert invoke({"resources": {"results": {}}}, ["--json"])[0] == 6


def check_redirects():
    body = (ROOT / "tests/fixtures/empty.json").read_bytes()
    args = ["search", "blue sky"]
    path = "https://" + cli.HOST + "/search/suggest.json"
    params = f"resources[limit]={cli.LIMIT}&resources[type]=product"
    equivalent = path + "?" + params + "&q=blue%20sky"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", equivalent)):
        result = cli.lookup(args)
        assert "error" not in result and result["results"] == []
    conflicting = b'{"resources":{"results":{"products":[{}],"products":[]}}}'
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(conflicting, "", equivalent)):
        assert cli.lookup(args)["error"]["code"] == 6
    for final in (path, path + "?" + params, equivalent + "&q=other",
                  equivalent.replace("blue", "red"), equivalent.replace("/search/", "/other/")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", final)):
            assert cli.lookup(args)["error"]["code"] == 6
    for extra in ({"errors": ["offline"]}, {"next": 2}):
        payload = json.dumps(dict(json.loads(body), **extra)).encode()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(payload, "", equivalent)):
            assert cli.lookup(args)["error"]["code"] == 6


if __name__ == "__main__":
    check_answers()
    check_redirects()
    check_empty_listing()
    report = audit_skill(ROOT)
    if report["ok"]:
        check_cli()
        report["checks"].extend(["variants", "suggestions", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
