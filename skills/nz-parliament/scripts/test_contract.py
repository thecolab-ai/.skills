#!/usr/bin/env python3
"""Deterministic repository contract and fixture tests for nz-parliament."""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
FIXTURES = SKILL_DIR / "tests" / "fixtures"
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402


def _load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_resolve_bill_exact_match_and_rejects_unrelated() -> None:
    search_fx = _load_fixture("search_results.json")
    detail_fx = _load_fixture("bill_detail.json")

    def fake_request(url: str, *, payload=None, timeout: int = 15):
        if url == cli.SEARCH_URL:
            return search_fx
        if url.endswith("/11111111-2222-3333-4444-555555555555"):
            return detail_fx
        raise AssertionError(f"unexpected URL requested: {url}")

    with mock.patch.object(cli, "_request", side_effect=fake_request):
        # Exact bill_number match works (case-insensitive & trimmed).
        detail = cli.resolve_bill(" 324-1 ")
        assert detail["id"] == "11111111-2222-3333-4444-555555555555", detail
        assert detail["bill_number"] == "324-1", detail
        assert detail["select_committee"] == "Environment Committee", detail
        assert len(detail["stages"]) == 2, detail

        # Direct GUID lookup works.
        by_guid = cli.resolve_bill("11111111-2222-3333-4444-555555555555")
        assert by_guid["title"] == "Climate Change Response Amendment Bill"

        # Non-matching bill number MUST NOT silently return found[0] (324-1 or 101-1).
        try:
            cli.resolve_bill("999-9")
            raise AssertionError("expected error when bill_number does not match")
        except cli.ApiError as exc:
            assert exc.code == 2, exc.code
            assert "999-9" in str(exc), str(exc)


def test_schema_drift_empty_and_non_dict_fail_closed() -> None:
    for bad_search in ({}, {"foo": "bar"}, ["not-a-dict"], {"results": "bad"}, {"results": [123]}):
        with mock.patch.object(cli, "_request", return_value=bad_search):
            try:
                cli.search_bills(None, "current", 20, 1)
                raise AssertionError(f"expected SchemaError for {bad_search!r}")
            except cli.SchemaError as exc:
                assert exc.code == 6, exc.code

    # Valid empty results list still succeeds.
    with mock.patch.object(cli, "_request", return_value={"page": 1, "pageSize": 20, "totalResults": 0, "results": []}):
        empty = cli.search_bills("no-such-term", "all", 20, 1)
        assert empty["count"] == 0 and empty["results"] == []

    for bad_detail in ({}, {"Id": "111"}, ["list"], None):
        try:
            cli.normalise_detail(bad_detail)  # type: ignore[arg-type]
            raise AssertionError(f"expected SchemaError for {bad_detail!r}")
        except cli.SchemaError as exc:
            assert exc.code == 6, exc.code

    # Empty HTTP body and non-finite JSON fail closed with exit 6.
    with mock.patch.object(cli.nzfetch, "fetch_text", return_value="   "):
        try:
            cli._request(cli.SEARCH_URL, payload={})
            raise AssertionError("expected SchemaError on empty body")
        except cli.SchemaError as exc:
            assert exc.code == 6, exc.code

    with mock.patch.object(cli.nzfetch, "fetch_text", return_value='{"totalResults": NaN, "results": []}'):
        try:
            cli._request(cli.SEARCH_URL, payload={})
            raise AssertionError("expected SchemaError on NaN JSON")
        except cli.SchemaError as exc:
            assert exc.code == 6, exc.code


def test_limit_and_page_validation_before_network() -> None:
    for argv in (
        ["bills", "--limit", "0", "--json"],
        ["bills", "--limit", "-5", "--json"],
        ["bills", "--limit", "51", "--json"],
        ["bills", "--page", "0", "--json"],
    ):
        err = io.StringIO()
        with mock.patch.object(cli, "_request", side_effect=AssertionError("network must not be called")), \
                redirect_stderr(err):
            rc = cli.main(argv)
        assert rc == 2, (argv, rc, err.getvalue())
        assert json.loads(err.getvalue())["error"] == "invalid_input"


def test_blocked_and_allowed_hosts_enforced() -> None:
    captured: dict[str, object] = {}

    def fake_fetch(url: str, **kwargs):
        captured["kwargs"] = kwargs
        raise cli.nzfetch.Blocked("radware waf")

    err = io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=fake_fetch), redirect_stderr(err):
        rc = cli.main(["bills", "--limit", "5", "--json"])
    assert rc == 4, (rc, err.getvalue())
    assert json.loads(err.getvalue())["error"] == "blocked"
    assert "bills.parliament.nz" in captured["kwargs"]["allowed_hosts"]  # type: ignore[index]


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    test_resolve_bill_exact_match_and_rejects_unrelated()
    test_schema_drift_empty_and_non_dict_fail_closed()
    test_limit_and_page_validation_before_network()
    test_blocked_and_allowed_hosts_enforced()
    print("[PASS] nz-parliament resolve_bill, schema drift, validation, and fixture contract tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
