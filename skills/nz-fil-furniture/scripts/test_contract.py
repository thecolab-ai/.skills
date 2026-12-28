#!/usr/bin/env python3
"""Exercise FIL products and pagination offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch
import cli
from smoke_test import PAGE, check_fixture
from contract_test import audit_skill


def run(args, code, data=PAGE):
    out = StringIO()
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[data]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(cli.API)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def checks():
    check_fixture()
    query = ["desk"]
    result = run(["desk & chair"], 0)
    assert "search=desk+%26+chair" in result["meta"]["source_url"]
    for args in ([" "], ["chair", "--page", "0"], ["chair", "--unknown"]):
        run(args, 2)
    headers = PAGE["headers"]
    second = dict(PAGE, headers=dict(headers, **{"X-WP-Total": 12, "X-WP-TotalPages": 2}))
    meta = run(["desk", "--page", "2"], 0, second)["meta"]
    assert not meta["paging_complete"] and meta["next_page"] is None and meta["page"] == 2
    run(["desk", "--page", "3"], 2, dict(second, body=[]))
    empty = run(query, 0, dict(PAGE, body=[], headers=dict(headers, **{"X-WP-Total": 0, "X-WP-TotalPages": 0})))
    assert empty["results"] == [] and empty["meta"]["paging_complete"]
    none = dict(PAGE, body=[], headers=dict(headers, **{"X-WP-Total": 0, "X-WP-TotalPages": 0}))
    run(query, 6, dict(none, pagination={"next": "?page=2"}))
    for bad in (None, {}, dict(none, error={"message": "Service unavailable"}), dict(PAGE, body=[]), dict(PAGE, body=[None, {}]),
                dict(PAGE, headers=dict(headers, **{"X-WP-TotalPages": 4})),
                dict(PAGE, headers=dict(headers, **{"Last-Modified": 4000000000}))):
        run(query, 6, bad)
    old = dict(PAGE, headers=dict(headers, **{"Last-Modified": 1}))
    assert "30 days" in run(query, 0, old)["meta"]["note"]
    a, b = PAGE["body"]
    for broken in (dict(a, name=None), dict(a, prices={}), dict(a, type="variable"),
                   dict(a, prices=dict(a["prices"], currency_code="AUD")),
                   dict(a, prices=dict(a["prices"], price="0")), {}):
        d = run(query, 0, dict(PAGE, body=[broken, b]))
        assert d["meta"]["partial"] and d["meta"]["skipped"][0].startswith("row 1")
        assert d["meta"]["skipped_count"] == 1 and d["results"][0]["id"] == 2
    missing = run(query, 0, dict(PAGE, body=[a]))["meta"]
    assert missing["partial"] and missing["skipped_count"] == 1
    duplicate = dict(PAGE, body=[a, a, b], headers=dict(headers, **{"X-WP-Total": 3}))
    assert run(query, 0, duplicate)["meta"]["skipped_count"] == 2
    run(query, 4, {"status": 429})
    run(query, 4, {"status": 429, "body": {"message": "Rate limit exceeded", "error": "quota"}})
    run(query, 4, cli.nzfetch.Blocked("403"))
    run(query, 5, cli.nzfetch.FetchError("timeout"))
    assert run(query, 4, cli.nzfetch.RateLimited("429", retry_after="60"))["error"]["retry_after"] == "60"
    out = StringIO()
    with patch.object(cli.nzfetch, "fetch_json", return_value=duplicate), redirect_stdout(out):
        assert cli.main(query) == 0
    assert "Partial page. Skipped 2 row 1 ID 1 row 2 ID 1" in out.getvalue()


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["NZD listing prices", "stock labels", "pagination", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
