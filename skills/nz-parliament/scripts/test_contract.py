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


# ---------------------------------------------------------------------------
# Resolution regressions (Hawk review #415). These patch the nzfetch transport
# so the real _request -> search_bills -> resolve_bill -> CLI path is exercised.
# ---------------------------------------------------------------------------

GUID_CLIMATE = "11111111-2222-3333-4444-555555555555"
GUID_TAX = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
GUID_P53_31 = "53535353-0000-0000-0000-000000000031"
GUID_P54_31 = "54545454-0000-0000-0000-000000000031"
GUID_P53_STAT = "53535353-0000-0000-0000-000000000200"
GUID_P54_STAT = "54545454-0000-0000-0000-000000000045"


def _summary(bid: str, title, number, parliament) -> dict:
    return {"id": bid, "title": title, "billNumber": number, "itemType": "Government",
            "status": "Active", "parliamentNumber": parliament}


def _detail(bid: str, title: str, number: str, parliament: int) -> dict:
    return {"Id": bid, "Title": title, "BillNumber": number, "ParliamentNumber": parliament}


TAX = _summary(GUID_TAX, "Unrelated Tax Amendment Bill", "101-1", 54)
CLIMATE = _summary(GUID_CLIMATE, "Climate Change Response Amendment Bill", "324-1", 54)
P53_31 = _summary(GUID_P53_31, "Regulatory Standards Bill", "31-1", 53)
P54_31 = _summary(GUID_P54_31, "Fast-track Approvals Bill", "31-1", 54)
P53_STAT = _summary(GUID_P53_STAT, "Statutes Amendment Bill", "200-1", 53)
P54_STAT = _summary(GUID_P54_STAT, "Statutes Amendment Bill", "45-1", 54)

DETAILS = {
    GUID_CLIMATE: _detail(GUID_CLIMATE, "Climate Change Response Amendment Bill", "324-1", 54),
    GUID_TAX: _detail(GUID_TAX, "Unrelated Tax Amendment Bill", "101-1", 54),
    GUID_P53_31: _detail(GUID_P53_31, "Regulatory Standards Bill", "31-1", 53),
    GUID_P54_31: _detail(GUID_P54_31, "Fast-track Approvals Bill", "31-1", 54),
    GUID_P53_STAT: _detail(GUID_P53_STAT, "Statutes Amendment Bill", "200-1", 53),
    GUID_P54_STAT: _detail(GUID_P54_STAT, "Statutes Amendment Bill", "45-1", 54),
}


def _run(argv: list[str], search_body, detail_bodies: dict | None = None) -> tuple[int, str, str]:
    """Run the CLI with nzfetch.fetch_text mocked; bodies may be objects or raw strings."""
    details = DETAILS if detail_bodies is None else detail_bodies

    def as_text(body) -> str:
        return body if isinstance(body, str) else json.dumps(body)

    def fake_fetch(url: str, **kwargs):
        if url == cli.feeds.CURRENT_PARLIAMENT_URL:
            return "55"
        if url == cli.SEARCH_URL:
            assert search_body is not None, "network must not be called"
            return as_text(search_body)
        prefix = cli.BILL_URL + "/"
        if url.startswith(prefix) and url[len(prefix):] in details:
            return as_text(details[url[len(prefix):]])
        raise AssertionError(f"unexpected URL requested: {url}")

    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=fake_fetch), \
            redirect_stdout(out), redirect_stderr(err):
        try:
            rc = cli.main(argv)
        except SystemExit as exc:  # argparse errors
            rc = int(exc.code or 0)
    return rc, out.getvalue(), err.getvalue()


def _results(*items) -> dict:
    return {"page": 1, "pageSize": 20, "totalResults": len(items), "results": list(items)}


def _expect_error(argv, search_body, code: int, error: str, details=None) -> str:
    rc, out, err = _run(argv + ["--json"], search_body, details)
    assert rc == code, (argv, rc, out, err)
    assert out == "", (argv, out)
    assert "Traceback" not in err, err
    assert json.loads(err)["error"] == error, (argv, err)
    return json.loads(err)["message"]


def _expect_bill(argv, search_body, bill_id: str) -> dict:
    rc, out, err = _run(argv + ["--json"], search_body)
    assert rc == 0, (argv, rc, err)
    data = json.loads(out)
    assert data["id"] == bill_id, (argv, data)
    return data


def test_hawk_failing_inputs() -> None:
    # Row 11: bill numbers restart each Parliament -> ambiguity error listing candidates.
    msg = _expect_error(["bill", "31-1"], _results(P53_31, P54_31), 2, "invalid_input")
    for needle in ("31-1", "Parliament 53", "Parliament 54", "Regulatory Standards Bill",
                   "Fast-track Approvals Bill", GUID_P53_31, GUID_P54_31, "--parliament"):
        assert needle in msg, (needle, msg)
    # Row 12: repeated title -> ambiguity error.
    msg = _expect_error(["bill", "Statutes Amendment Bill"], _results(P53_STAT, P54_STAT), 2, "invalid_input")
    for needle in ("200-1", "45-1", GUID_P53_STAT, GUID_P54_STAT):
        assert needle in msg, (needle, msg)
    # Row 13: int billNumber -> schema failure, no traceback.
    _expect_error(["bill", "324-1"], _results(_summary(GUID_CLIMATE, "Climate", 324, 54)), 6, "schema_failure")
    # Row 14: list title -> schema failure, no traceback.
    _expect_error(["bill", "x"], _results(_summary(GUID_CLIMATE, ["x"], "324-1", 54)), 6, "schema_failure")
    # Same drift on the listing command and for a non-string id.
    _expect_error(["bills"], _results(_summary(GUID_CLIMATE, ["x"], "324-1", 54)), 6, "schema_failure")
    _expect_error(["bill", "324-1"], _results(_summary(12345, "Climate", "324-1", 54)), 6, "schema_failure")  # type: ignore[arg-type]


def test_hawk_passing_probe_rows() -> None:
    both = _results(TAX, CLIMATE)
    # Rows 1-5: no exact match must not guess.
    for ref in ("999-1", "Climate Change Response Amendment", "tax", "324", "324-2"):
        _expect_error(["bill", ref], both, 2, "invalid_input")
    # Row 6: 324-1 listed second.
    _expect_bill(["bill", "324-1"], both, GUID_CLIMATE)
    # Row 7: padded number.
    _expect_bill(["bill", " 324-1 "], both, GUID_CLIMATE)
    # Row 8: exact title, different case, with Tax listed first.
    _expect_bill(["bill", "climate change response AMENDMENT bill"], both, GUID_CLIMATE)
    # Row 9: GUID goes straight to detail.
    _expect_bill(["bill", GUID_CLIMATE], {"unused": True}, GUID_CLIMATE)
    # Row 10: keyword search with hits, and a legitimately empty search.
    rc, out, err = _run(["bills", "-k", "climate", "--json"], _results(CLIMATE))
    assert rc == 0 and json.loads(out)["count"] == 1, (rc, out, err)
    rc, out, err = _run(["bills", "-k", "zzzz", "--json"], _results())
    assert rc == 0 and json.loads(out)["count"] == 0, (rc, out, err)
    # Rows 15-17: HTML body, list body, NaN -> exit 6.
    _expect_error(["bill", "324-1"], "<html><body>Error</body></html>", 6, "schema_failure")
    _expect_error(["bill", "324-1"], [], 6, "schema_failure")
    _expect_error(["bills"], '{"totalResults": NaN, "results": []}', 6, "schema_failure")
    # Row 18: detail {} / [1] / empty body -> exit 6.
    for bad in ({}, [1], ""):
        _expect_error(["bill", GUID_CLIMATE], both, 6, "schema_failure", {GUID_CLIMATE: bad})
    # Row 19: --limit 0 and a blank bill ref -> exit 2 before network.
    _expect_error(["bills", "--limit", "0"], None, 2, "invalid_input")
    _expect_error(["bill", "  "], None, 2, "invalid_input")


def test_parliament_qualifier_and_nearby_inputs() -> None:
    ambiguous = _results(P53_31, P54_31, TAX)
    # --parliament narrows a repeated bill number to one bill.
    assert _expect_bill(["bill", "31-1", "--parliament", "54"], ambiguous, GUID_P54_31)["parliament"] == 54
    assert _expect_bill(["bill", "31-1", "--parliament", "53"], ambiguous, GUID_P53_31)["parliament"] == 53
    # ...and a repeated title.
    _expect_bill(["bill", "Statutes Amendment Bill", "--parliament", "54"], _results(P53_STAT, P54_STAT), GUID_P54_STAT)
    # A Parliament with no such bill is invalid input, not a guess.
    msg = _expect_error(["bill", "31-1", "--parliament", "52"], ambiguous, 2, "invalid_input")
    assert "Parliament 52" in msg, msg
    _expect_error(["bill", "31-1", "--parliament", "0"], ambiguous, 2, "invalid_input")
    # GUID with a mismatched Parliament is rejected after detail fetch.
    _expect_error(["bill", GUID_P53_31, "--parliament", "54"], {}, 2, "invalid_input")
    # The same bill listed twice is not ambiguous.
    _expect_bill(["bill", "324-1"], _results(CLIMATE, dict(CLIMATE), TAX), GUID_CLIMATE)
    # A null billNumber/title (e.g. an untitled entry) is tolerated, not drift.
    _expect_bill(["bill", "324-1"], _results(_summary(GUID_TAX, None, None, 54), CLIMATE), GUID_CLIMATE)
    # Human-readable ambiguity message on stderr, nothing on stdout.
    rc, out, err = _run(["bill", "31-1"], ambiguous)
    assert rc == 2 and out == "" and "matches 2 bills" in err, (rc, out, err)


CURRENT = "https://selectcommittees.parliament.nz/api/configuration/currentParliament"
QUESTION = _load_fixture("written_question.json")
PETITIONS = _load_fixture("petitions.json")


def _run_feed(argv: list[str], fetch) -> tuple[int, dict, dict]:
    """Run the CLI with the network replaced by ``fetch(url, payload)``."""
    def fake(url, *, data=None, **_kw):
        answer = fetch(url, json.loads(data) if data else None)
        if isinstance(answer, Exception):
            raise answer
        return json.dumps(answer)

    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=fake), redirect_stdout(out), redirect_stderr(err):
        code = cli.main([*argv, "--json"])
    return code, json.loads(out.getvalue() or "{}"), json.loads(err.getvalue() or "{}")


def test_bills_are_compared_with_the_current_parliament() -> None:
    row = {"id": GUID_P54_31, "title": "Example Bill", "billNumber": "353-1", "itemType": "Government"}
    listing = {"results": [{**row, "parliamentNumber": 54}, {**row, "parliamentNumber": 55}, {**row, "parliamentNumber": None}],
               "totalResults": 92, "page": 1, "pageSize": 3}
    code, data, _ = _run_feed(["bills", "--limit", "3"], lambda url, _p: 55 if url == CURRENT else listing)
    assert code == 0 and data["current_parliament"] == 55, data
    assert [b["from_current_parliament"] for b in data["results"]] == [False, True, None], data["results"]
    assert data["from_earlier_parliament"] == 1 and data["reinstatement_checked"] is False
    assert any("reinstated" in w and "not checked" in w for w in data["warnings"]), data["warnings"]

    # The human output must not call an old bill current either.
    out = io.StringIO()
    with mock.patch.object(cli, "_request", side_effect=lambda url, payload=None: 55 if url == CURRENT else listing), redirect_stdout(out):
        assert cli.main(["bills"]) == 0
    assert "92 current bills" not in out.getvalue() and "Parliament: 54 (earlier than the current one, 55" in out.getvalue(), out.getvalue()

    empty = {"results": [], "totalResults": 92, "page": 99, "pageSize": 0}
    assert _run_feed(["bills", "--page", "99"], lambda url, _p: 55 if url == CURRENT else empty)[0] == 2

    # Current Parliament unavailable: bills still list, but nothing is called current.
    code, data, _ = _run_feed(["bills"], lambda url, _p: cli.nzfetch.FetchError("HTTP 503") if url == CURRENT else listing)
    assert code == 0 and data["current_parliament"] is None
    assert {b["from_current_parliament"] for b in data["results"]} == {None}
    assert "could not be confirmed" in data["warnings"][0], data["warnings"]


def _questions_feed(rows, total, honoured=("keyword", "dateFrom", "dateTo", "parliament", "ministers", "members")):
    impossible = cli.feeds.IMPOSSIBLE

    def fetch(url, payload):
        if url == CURRENT:
            return 55
        if url.endswith("searchFilters"):
            person = {"MemberId": "55d0b7a4-a2c9-4c38-9b77-475311a48a89", "DisplayName": "Brown, Hon Simeon"}
            other = {"MemberId": "65d0b7a4-a2c9-4c38-9b77-475311a48a89", "DisplayName": "Brown, Jo"}
            return {"Ministers": {"54": [person]}, "Members": {"53": [{**person, "DisplayName": "Brown, Simeon"}], "54": [person, other]}}
        if any(payload.get(name) == impossible[name] for name in honoured):
            return {"value": [], "@odata.count": 0}
        if set(payload) == {"page", "pageSize"}:
            return {"value": [QUESTION], "@odata.count": 683552}
        return {"value": rows if payload["page"] == 1 else [], "@odata.count": total}
    return fetch


def test_written_questions() -> None:
    code, data, err = _run_feed(["questions", "housing", "--from", "2026-09-01", "--minister", "simeon brown"], _questions_feed([QUESTION], 1))
    assert code == 0, err
    assert data["filters_verified"] == ["dateFrom", "keyword", "ministers"] and data["complete"] is True
    assert data["meta"]["latest_data"] == "2026-09-15" and data["matched_names"] == {"minister": ["Brown, Hon Simeon"]}
    item = data["results"][0]
    assert item["asked_by"] == "Chlöe Swarbrick" and item["status"] == "answered" and item["last_modified"].endswith("+13:00")

    # The feed answers an ignored filter with everything: that must be an error.
    for flag, value, name in (("--from", "2026-09-01", "dateFrom"), ("--to", "2026-09-30", "dateTo"),
                              ("--parliament", "54", "parliament"), ("--minister", "Simeon Brown", "ministers")):
        honoured = {"keyword", "dateFrom", "dateTo", "parliament", "ministers", "members"} - {name}
        code, data, err = _run_feed(["questions", flag, value], _questions_feed([QUESTION], 1, honoured))
        assert code == 6 and name in err["message"] and not data, (flag, code, err)

    # A row outside the filter, a short page, or an answer with no count is never a success.
    assert _run_feed(["questions", "--from", "2026-09-20"], _questions_feed([QUESTION], 1))[0] == 6
    assert _run_feed(["questions", "housing"], _questions_feed([QUESTION], 7))[0] == 6
    assert _run_feed(["questions", "housing"], lambda url, _p: {"value": []})[0] == 6

    # Unknown or ambiguous filter values are input errors.
    feed = _questions_feed([QUESTION], 1)
    for argv in (["--member", "Brown"], ["--member", "Nobody Atall"], ["--minister", "Health"], ["--parliament", "56"],
                 ["--parliament", "12"], ["--from", "2026-13-01"], ["--from", "2026-02-02", "--to", "2026-01-01"], ["housing", "--page", "9"], [" "]):
        code, _, err = _run_feed(["questions", *argv], feed)
        assert code == 2 and err["error"] == "invalid_input", (argv, code, err)
    assert _run_feed(["questions", "--member", "Simeon Brown", "--parliament", "53"], feed)[0] == 6  # row is from the 54th

    # No match is an honest zero.
    code, data, _ = _run_feed(["questions", "housing"], _questions_feed([], 0))
    assert code == 0 and data["total"] == 0 and data["results"] == []


def test_single_written_question() -> None:
    near = {**QUESTION, "questionNumber": 140952, "id": "x"}
    code, data, _ = _run_feed(["question", "40952", "2026"], lambda url, _p: {"value": [near, QUESTION], "@odata.count": 2})
    assert code == 0 and data["number"] == 40952 and data["reply"]
    code, _, err = _run_feed(["question", "40952", "2026"], lambda url, _p: {"value": [near], "@odata.count": 1})
    assert code == 2 and "no written question" in err["message"]


def _petitions_feed(rows, detail=None, honoured=("keyword", "status", "parliament")):
    def fetch(url, payload):
        if url == CURRENT:
            return 55
        if payload is None:
            return detail
        ignored = not any(payload.get(n) == cli.feeds.IMPOSSIBLE[n] or payload.get(n) == "999" for n in honoured)
        shown = rows[: payload["pageSize"]] if ignored else []
        return {"results": shown, "totalResults": len(rows) if ignored else 0}
    return fetch


def test_petitions_never_return_or_search_petitioners() -> None:
    detail = {"request": "That the House fund screening for lung disease", "reason": "Too many people wait."}
    code, data, err = _run_feed(["petitions", "--sort", "signatures"], _petitions_feed(PETITIONS))
    assert code == 0, err
    assert [p["subject"] for p in data["results"]] == ["Fund lung cancer screening", "Keep the local pool open", "Petition 1999/0022"], data
    assert "Example" not in json.dumps(data), data

    # Label says Open but signing ended: the date decides.
    closed = data["results"][1]
    assert closed["status"] == "Closed For Signatures" and closed["status_as_published"] == "Open" and closed["open_for_signatures"] is False

    # On the closing day the feed may already count it as closed: say unknown, do not fail.
    today = cli.feeds.datetime.now(cli.feeds.NZ).date().isoformat()
    code, data, err = _run_feed(["petitions", "--status", "closed-for-signatures"], _petitions_feed([{**PETITIONS[1], "iobClosingDate": f"{today}T00:00:00Z"}]))
    assert code == 0 and data["results"][0]["open_for_signatures"] is None, err

    # A search on a petitioner's name returns nothing; a search on the topic still works.
    code, data, _ = _run_feed(["petitions", "Alex Example"], _petitions_feed(PETITIONS[:1], detail))
    assert code == 0 and data["results"] == [] and data["total"] == 0, data
    code, data, _ = _run_feed(["petitions", "example lung"], _petitions_feed(PETITIONS[:1], {**detail, "request": "An example for lung disease"}))
    assert code == 0 and data["count"] == 1, data

    assert _run_feed(["petitions", "pool"], _petitions_feed(PETITIONS, honoured=("status",)))[0] == 6
    assert _run_feed(["petitions", "--status", "open"], _petitions_feed(PETITIONS, honoured=("keyword",)))[0] == 6
    assert _run_feed(["petitions", "--status", "lapsed"], _petitions_feed(PETITIONS))[0] == 6
    assert _run_feed(["petitions", "--sort", "signatures"], _petitions_feed(PETITIONS[::-1]))[0] == 6
    assert _run_feed(["petitions"], _petitions_feed([]))[0] == 6
    assert _run_feed(["petitions"], _petitions_feed([{**PETITIONS[0], "title": "Alex Example wants screening"}]))[0] == 6


def test_petition_detail() -> None:
    guid = PETITIONS[0]["id"]
    detail = {"id": guid, "title": PETITIONS[0]["title"], "request": "That the House note Alex Example's request",
              "reason": "private reasons", "status": {"statusName": "Open", "statusDate": "2026-09-09T00:00:00+12:00"},
              "statuses": [], "signatureCount": 5, "isClosed": True, "signatureClosingDate": "2026-12-01T00:00:00+13:00",
              "presentingMember": "Someone", "reports": [{"id": "r1", "title": "Petition of Alex Example", "status": "Final", "presentedDate": None}]}
    code, data, _ = _run_feed(["petition", guid], lambda url, _p: detail)
    assert code == 0 and data["status"] == "Closed For Signatures" and data["open_for_signatures"] is False
    assert "Alex" not in json.dumps(data) and "private reasons" not in json.dumps(data) and "Someone" not in json.dumps(data), data
    assert _run_feed(["petition", "Alex Example"], lambda url, _p: detail)[0] == 2
    assert _run_feed(["petition", guid], lambda url, _p: cli.nzfetch.FetchError(f"HTTP 404 from {url}"))[0] == 2
    assert _run_feed(["petition", guid], lambda url, _p: {**detail, "id": "other"})[0] == 6
    assert _run_feed(["petition", guid], lambda url, _p: cli.nzfetch.Blocked("challenge"))[0] == 4


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    test_resolve_bill_exact_match_and_rejects_unrelated()
    test_schema_drift_empty_and_non_dict_fail_closed()
    test_limit_and_page_validation_before_network()
    test_blocked_and_allowed_hosts_enforced()
    test_hawk_failing_inputs()
    test_hawk_passing_probe_rows()
    test_parliament_qualifier_and_nearby_inputs()
    test_bills_are_compared_with_the_current_parliament()
    test_written_questions()
    test_single_written_question()
    test_petitions_never_return_or_search_petitioners()
    test_petition_detail()
    print("[PASS] nz-parliament resolve_bill, schema drift, validation, and fixture contract tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
