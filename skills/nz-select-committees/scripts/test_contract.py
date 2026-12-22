#!/usr/bin/env python3
"""Deterministic repository, feed and privacy tests for nz-select-committees."""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402
import select_committees as sc  # noqa: E402

FEED = json.loads((SKILL_DIR / "tests/fixtures/feed.json").read_text(encoding="utf-8"))
OPEN, DETAIL, REPORT = FEED["open"], FEED["open_detail"], FEED["report"]
HEALTH = "565aaaa0-4bde-4af2-80b4-98cb1a9c9ca6"
ITEM = "11111111-2222-3333-4444-555555555555"
BRIEFING = {**REPORT, "id": ITEM, "title": "Briefing on example matters", "documentType": "Briefing", "itemType": None, "selectCommittee": "Health"}
BRIEFING_DETAIL = {"Id": ITEM, "DocumentType": "Briefing", "Title": "Briefing on example matters", "ParliamentNumber": 54, "Location": "Health", "BeforeCommittee": True,
                   "PublicSubmissionCalledDeadline": "2099-01-01T00:00:00+13:00", "DocumentDate": "2026-07-22T00:00:00+12:00",
                   "Reports": [{"Id": REPORT["id"], "Title": "Petition of Alex Example", "PresentedDate": "2026-09-15T00:00:00+12:00", "AttachmentId": ITEM}]}
EVIDENCE = {"id": ITEM, "title": "Alex Example", "subtitle": "Briefing on example matters", "documentType": "Evidence", "parliamentNumber": 54, "dateReleased": "2026-07-21T00:00:00Z"}
RANGES = {"indexLookupsBusiness": {"parliamentCommitteeRanges": {"54": [{"id": HEALTH, "name": "Health Committee"}, {"id": "a", "name": "Foreign Affairs, Defence and Trade Committee"}, {"id": "b", "name": "Māori Affairs Committee"}]}}}


def feed(ignored=(), totals=None, **rows):
    """Stand-in feed. ``rows`` maps a kind to its records; ``ignored`` filters are silently dropped."""
    kinds = {number: kind for kind, number in cli.PRESETS.items()}

    def answer(url, payload):
        if url == cli.CURRENT:
            return 55
        if url == cli.COMMITTEES:
            return [{"id": HEALTH, "name": "Health Committee", "parliamentNumber": 55, "contactEmail": "Health@parliament.govt.nz"}]
        if url == cli.FILTERS:
            return RANGES
        if url.startswith(cli.CALL):
            return DETAIL
        if payload is None:
            return BRIEFING_DETAIL
        if any(payload.get(name) == value and name not in ignored for name, value in cli.IMPOSSIBLE.items()):
            return {"results": [], "totalResults": 0}
        kind = kinds[payload["documentPreset"]]
        found = [row for row in rows.get(kind, []) if "parliament" in ignored or payload.get("parliament") in {None, str(row["parliamentNumber"])}]
        total = (totals or {}).get(kind, len(found))
        start = (payload["page"] - 1) * payload["pageSize"]
        return {"results": found[start: start + payload["pageSize"]], "totalResults": total}
    return answer


def run(argv: list[str], source) -> tuple[int, dict, dict]:
    def fetch(url, *, data=None, **_kw):
        if isinstance(source, BaseException):
            raise source
        return source if isinstance(source, str) else json.dumps(source(url, json.loads(data) if data else None))

    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=fetch), mock.patch.object(sys, "argv", ["cli.py", *argv, "--json"]), \
            redirect_stdout(out), redirect_stderr(err):
        code = cli.main()
    assert "Traceback" not in err.getvalue(), err.getvalue()
    return code, json.loads(out.getvalue() or "{}"), json.loads(err.getvalue() or "{}")


def test_placeholder_closing_date_is_never_printed() -> None:
    source = feed(submissions=[OPEN])
    for argv in (["open-submissions"], ["item", f"CallForSubmissions/{DETAIL['id']}"], ["item", f"Briefing/{ITEM}"], ["closing-soon", "--days", "366"]):
        code, payload, err = run(argv, source)
        assert code == 0 and "2099" not in json.dumps(payload), (argv, err, payload)
    code, payload, _ = run(["open-submissions"], source)
    call = payload["data"][0]
    assert call["closing_date"] is None and call["closing_at"] is None and call["closing_date_note"] == "no closing date has been set" and call["status"] == "open"
    code, payload, _ = run(["closing-soon", "--days", "30"], source)
    assert payload["data"] == [] and any("1 open call(s) have no closing date" in note for note in payload["warnings"]), payload["warnings"]


def test_real_closing_times_are_new_zealand_time() -> None:
    soon = (datetime.now(sc.NZ) + timedelta(days=5)).date().isoformat()
    rows = [{**OPEN, "closingDateNz": f"{soon}T23:59:00Z"}, {**OPEN, "id": ITEM}]
    code, payload, _ = run(["closing-soon", "--days", "10"], feed(submissions=rows))
    assert code == 0 and [item["closing_date"] for item in payload["data"]] == [soon]
    assert payload["data"][0]["closing_at"].startswith(f"{soon}T23:59:00+1"), payload["data"][0]
    assert run(["closing-soon", "--days", "1"], feed(submissions=rows))[1]["data"] == []
    assert sc.parse_closing("2024-09-25T00:00:00+12:00") == ("2024-09-25", None, None)
    bad = {key: value for key, value in OPEN.items() if key != "closingDateNz"}
    assert run(["open-submissions"], feed(submissions=[bad]))[0] == 6


def test_closed_calls_are_not_listed_as_open() -> None:
    now = datetime.now(sc.NZ)
    past = [{**OPEN, "closingDateNz": f"{(now - timedelta(days=30)).date()}T23:59:00Z"}, {**OPEN, "id": ITEM, "closingDateNz": f"{(now - timedelta(minutes=2)):%Y-%m-%dT%H:%M:00Z}"}]
    live = {**OPEN, "id": HEALTH, "closingDateNz": f"{(now + timedelta(days=1)).date()}T23:59:00Z"}
    for argv in (["open-submissions"], ["closing-soon", "--days", "2"]):
        _, payload, err = run(argv, feed(submissions=[*past, live]))
        assert [item["id"][-36:] for item in payload["data"]] == [HEALTH], (argv, err, payload)
        assert any("2 call(s)" in note and "left out" in note for note in payload["warnings"]), payload["warnings"]


def test_item_and_evidence_say_what_was_covered() -> None:
    title = sc.public_title(REPORT["title"])
    source = feed(reports=[REPORT, {**REPORT, "id": HEALTH}])
    code, payload, err = run(["item", title], source)
    assert code == 0 and payload["total"] == 2 and all(item["id"].startswith("SelectCommitteeReport/") for item in payload["data"]), (payload, err)
    for given in (f"https://selectcommittees.parliament.nz/v/6/{ITEM}", f"v/6/{ITEM}"):
        code, _, err = run(["item", given], source)
        assert code == 2 and "id as printed" in err["message"], err
    code, payload, _ = run(["evidence", f"Briefing/{ITEM}", "--limit", "1"], feed(evidence=[EVIDENCE] * 3))
    assert payload["complete"] is False and any("Showing 1 of 3" in note for note in payload["warnings"]), payload


def test_business_steps_back_to_the_newest_records() -> None:
    code, payload, err = run(["business", "--committee", "health"], feed(business=[{**BRIEFING, "parliamentNumber": 51}]))
    assert code == 0 and payload["total"] == 1 and any("so this is Parliament 51" in note for note in payload["warnings"]), (payload, err)


def test_private_names_are_left_out() -> None:
    for title, expected in (
        ("Petition of Alex Example: End bottom trawling", "Petition: End bottom trawling"),
        ("Petition of Sam Example on behalf of Friends: Fix it: now", "Petition: Fix it: now"),
        ("Petition 1999/0022 of Jo Example and 32 others", "Petition 1999/0022 (petitioner's name left out)"),
        ("Petition of Jo Example: Petition 1999/0022 of Jo Example", "Petition: Petition 1999/0022"),
        ("Petitions of Alex Example and Sam Example ", "Petitions (petitioner's name left out)"),
        ("Briefing on endometriosis and Petition of Alex Example", "Briefing on endometriosis and Petition (petitioner's name left out)"),
        ("Three petitions about curriculum subjects", "Three petitions about curriculum subjects"),
        ("Special report on the Commerce (Promoting Competition) Bill", "Special report on the Commerce (Promoting Competition) Bill"),
    ):
        assert sc.public_title(title) == expected, (title, sc.public_title(title))
    code, payload, err = run(["evidence", f"Briefing/{ITEM}"], feed(evidence=[EVIDENCE, {**EVIDENCE, "subtitle": "Another item"}]))
    assert code == 0, err
    item = payload["data"][0]
    assert item["evidence_total"] == 1 and item["evidence"][0]["date_released"] == "2026-07-21" and item["evidence_complete"] is True
    assert "Alex" not in json.dumps(payload) and "Example" not in json.dumps(payload), payload
    # A title search cannot be used to look up a petitioner or a submitter.
    petition = {**BRIEFING, "title": "Petition of Alex Example: End bottom trawling", "documentType": "Petition"}
    assert run(["item", "Alex Example"], feed(business=[petition]))[1]["data"] == []
    assert run(["evidence", "Alex Example"], feed(business=[petition], evidence=[EVIDENCE]))[0] == 2


def test_business_and_reports() -> None:
    code, payload, err = run(["business", "--committee", "health"], feed(business=[BRIEFING]))
    assert code == 0, err
    assert payload["data"][0]["committee"] == "Health Committee" and payload["data"][0]["id"] == f"Briefing/{ITEM}"
    assert any("in Parliament 55 yet, so this is Parliament 54" in note for note in payload["warnings"])
    assert any("earlier Parliament" in note and "reinstated was not checked" in note for note in payload["warnings"])
    for name, message in (("affairs", "matches 2 committees"), ("Nonsense", "no select committee")):
        code, _, err = run(["business", "--committee", name], feed(business=[BRIEFING]))
        assert code == 2 and message in err["message"], err
    code, payload, _ = run(["reports", "--since", "2026-07-01", "--limit", "1"], feed(reports=[REPORT, REPORT]))
    assert code == 0 and payload["total"] == 2 and payload["complete"] is False and payload["data"][0]["date"] == REPORT["publicationDate"][:10]
    assert run(["reports", "--since", "2026-12-01"], feed(reports=[REPORT]))[0] == 6  # row from before the date
    assert run(["reports", "--since", "2026-07-01", "--page", "9"], feed(reports=[REPORT]))[0] == 2


def test_ignored_filters_and_short_pages_stop_the_command() -> None:
    for argv, name in ((["reports", "--since", "2026-07-01"], "dateFrom"), (["reports", "--since", "2026-07-01", "--parliament", "54"], "parliament"),
                       (["business", "--committee", "Health"], "selectCommittee"), (["item", "example matters"], "keyword")):
        code, _, err = run(argv, feed(ignored=(name,), reports=[REPORT], business=[BRIEFING], submissions=[OPEN]))
        assert code == 6 and name in err["message"], (argv, code, err)
    assert run(["reports", "--since", "2026-07-01"], feed(reports=[REPORT], totals={"reports": 7}))[0] == 6


def test_committees_say_membership_is_unavailable() -> None:
    code, payload, _ = run(["committees"], feed())
    row = payload["data"][0]
    assert code == 0 and row["parliament"] == 55 and row["membership"] is None and "unavailable" in row["membership_note"]


def test_exit_codes() -> None:
    fetch = cli.nzfetch
    for argv, source, code, name in (
        (["committees"], "<html><h1>Back soon</h1></html>", 6, "source_schema_failure"),
        (["committees"], "<html><body>Radware captcha page</body></html>", 4, "blocked"),
        (["committees"], fetch.FetchError("timed out"), 5, "source_unavailable"),
        (["committees"], fetch.Blocked("HTTP 403"), 4, "blocked"),
        (["committees"], fetch.FetchError("outbound URL host is not in the declared allowlist: validate.perfdrive.com"), 4, "blocked"),
        (["committees"], fetch.RateLimited("HTTP 429", retry_after="30"), 4, "rate_limited"),
        (["open-submissions"], lambda url, _p: 55 if url == cli.CURRENT else {"items": []}, 6, "source_schema_failure"),
        (["reports", "--since", "not-a-date"], AssertionError("must not fetch"), 2, "invalid_input"),
        (["reports", "--since", "2026-02-30"], AssertionError("must not fetch"), 2, "invalid_input"),
        (["closing-soon", "--days", "400"], AssertionError("must not fetch"), 2, "invalid_input"),
        (["item", ITEM], feed(), 2, "invalid_input"),
        (["item", "Briefing/00000000-1111-1111-1111-111111111111"], feed(), 6, "source_schema_failure"),  # wrong item came back
    ):
        got, _, err = run(argv, source)
        assert got == code and err["error"] == name, (argv, got, err)


def main() -> int:
    code = run_contract_test(SKILL_DIR)
    if code:
        return code
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print(f"[PASS] {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
