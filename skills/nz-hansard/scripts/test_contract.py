#!/usr/bin/env python3
"""Deterministic repository contract, feed and transcript tests for nz-hansard."""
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

TRANSCRIPT = (FIXTURES / "transcript-2026.html").read_text(encoding="utf-8")
OLD_TRANSCRIPT = (FIXTURES / "transcript-2010.html").read_text(encoding="utf-8")
RECORD = json.loads((FIXTURES / "search-record.json").read_text(encoding="utf-8"))
DAILY = {**RECORD, "id": "b5bd33be-9ee9-4615-b470-705c0034115a", "title": "Wednesday, 23 September 2026", "sittingDate": "2026-09-23T00:00:00Z",
         "documentType": "Daily", "documentSubtype": "Daily", "progress": "Corrected", "parliamentNumber": 54, "volumeNumber": 797, "memberId": None, "memberName": None}
DEBATE = {**DAILY, "id": "4fd74151-9888-b5d9-b881-eccd2836bf9c", "title": "Oral Questions to Ministers", "documentType": "Debate", "documentSubtype": "Debate"}
MEMBERS = {"Members": {"49": [{"MemberId": "m1", "DisplayName": "Foss, Hon Craig"}, {"MemberId": "m2", "DisplayName": "Smith, Dr Nick"}], "54": [{"MemberId": "m3", "DisplayName": "Smith, Jo"}]}}


def feed(rows=(), total=None, transcript=TRANSCRIPT, daily=DAILY, ignored=()):
    """A stand-in for the Hansard feed. ``ignored`` names filters it silently drops."""
    def answer(url, payload):
        if url.startswith(cli.TRANSCRIPT):
            return transcript
        if url == cli.FILTERS:
            return MEMBERS
        if any(payload.get(name) == value and name not in ignored for name, value in cli.IMPOSSIBLE.items()):
            return {"value": [], "@odata.count": 0}
        if payload.get("types") == ["Daily"]:
            return {"value": [daily] if daily else [], "@odata.count": 1 if daily else 0}
        found = list(rows)[: payload["pageSize"]] if payload["page"] == 1 else []
        return {"value": found, "@odata.count": len(rows) if total is None else total}
    return answer


def run(argv: list[str], source) -> tuple[int, dict, dict]:
    """Run cli.main with only nzfetch replaced. ``source`` is a feed function, a raw body or an exception."""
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


def test_transcript_attribution_follows_the_source_tags() -> None:
    code, payload, err = run(["latest", "--date", "2026-09-23"], feed())
    assert code == 0, err
    record = payload["data"]
    assert record["transcript_status"] == "corrected" and record["parliament"] == 54 and record["volume"] == "797"
    ids = [item["id"] for item in record["debates"]]
    assert ids[1:] == ["2026-09-23-finance", "2026-09-23-prime-minister"], ids
    privilege, finance, _ = record["debates"]
    # Later paragraphs of a speech stay with the speaker, not just the first one.
    assert privilege["turns"][0]["speaker"] == "SPEAKER" and privilege["turns"][0]["text"].count("\n") == 2, privilege["turns"]
    asked, answered, followed = finance["turns"]
    assert (asked["speaker"], asked["role_or_party"], asked["time"], asked["addressed_to"]) == ("RYAN HAMILTON", "National—Hamilton East", "14:06", "Minister of Finance")
    assert asked["text"].startswith("What has been the Government") and answered["speaker"] == "Hon NICOLA WILLIS"
    assert followed["speaker"] == "Ryan Hamilton", followed  # supplementary questions use ordinary capitals
    assert "feed_ids" not in finance and "section_id" not in finance


def test_votes_and_table_notes_are_not_quoted_as_speech() -> None:
    old_daily = {**DAILY, "sittingDate": "2010-12-09T00:00:00Z", "progress": "Final", "parliamentNumber": 49}
    code, payload, err = run(["latest", "--date", "2010-12-09"], feed(transcript=OLD_TRANSCRIPT, daily=old_daily))
    assert code == 0, err
    record = payload["data"]
    first = record["turns"][0]
    assert first["speaker"] == "Hon TREVOR MALLARD" and first["on_behalf_of"] == "Hon DAVID PARKER (Labour)", first
    minister = record["turns"][-1]
    assert minister["speaker"] == "Hon CHRISTOPHER FINLAYSON" and minister["on_behalf_of"].startswith("Minister in charge"), minister
    spoken = "\n".join(turn["text"] for turn in record["turns"])
    assert "party vote was called" in record["text"] and "Bill read a first time." in record["text"]
    assert "party vote was called" not in spoken and "Bill read a first time." not in spoken and "Ayes" not in spoken
    # 2010 headed the section "Questions for Oral Answer".
    code, payload, _ = run(["oral-questions", "--date", "2010-12-09"], feed(transcript=OLD_TRANSCRIPT, daily=old_daily))
    assert code == 0 and len(payload["data"]) == 1


def test_archive_search_uses_the_feed() -> None:
    code, payload, err = run(["search", "tax", "--from", "2026-09-01", "--limit", "1"], feed([DEBATE], total=40))
    assert code == 0, err
    assert payload["total"] == 40 and payload["complete"] is False
    assert payload["data"][0]["id"] == "2026-09-23-4fd74151-9888-b5d9-b881-eccd2836bf9c"
    assert payload["warnings"][0] == "Newest published sitting: 2026-09-23 (Parliament 54)."
    # That ID leads to the full text of every question in the section.
    code, payload, err = run(["debate", payload["data"][0]["id"]], feed())
    assert code == 0 and [item["title"] for item in payload["data"]] == ["Finance", "Prime Minister"], err
    code, payload, _ = run(["debate", "2026-09-23-finance"], feed())
    assert code == 0 and len(payload["data"]) == 1

    # A filter the feed ignores must stop the search, not widen it.
    for argv, name in ((["search", "tax"], "keyword"), (["search", "tax", "--from", "2026-01-01"], "dateFrom"),
                       (["search", "tax", "--to", "2026-12-01"], "dateTo"), (["search", "tax", "--parliament", "54"], "parliament"),
                       (["speaker", "Craig Foss"], "members")):
        code, _, err = run(argv, feed([DEBATE], ignored=(name,)))
        assert code == 6 and name in err["message"], (argv, code, err)
    assert run(["search", "tax", "--parliament", "53"], feed([DEBATE]))[0] == 6  # row outside the filter
    assert run(["search", "tax"], feed([DEBATE], total=7))[0] == 6  # short page
    assert run(["search", "tax", "--page", "3"], feed([DEBATE]))[0] == 2
    code, payload, _ = run(["search", "tax"], feed([]))
    assert code == 0 and payload["data"] == [] and payload["total"] == 0 and payload["complete"] is True
    assert run(["search", "tax"], feed([], daily=None))[0] == 6  # an empty feed is not "no match"


def test_speaker_and_bill() -> None:
    row = {**RECORD, "memberId": "m1"}
    code, payload, err = run(["speaker", "craig foss"], feed([row]))
    assert code == 0 and payload["data"][0]["speaker"] == "CRAIG FOSS (National—Tukituki)" and payload["data"][0]["transcript_status"] == "official", err
    code, _, err = run(["speaker", "Smith"], feed([row]))
    assert code == 2 and "matches 2 MPs" in err["message"], err
    assert run(["speaker", "Nobody"], feed([row]))[0] == 2
    assert run(["speaker", "Craig Foss"], feed([{**row, "memberId": "m9"}]))[0] == 6

    bill = {**DEBATE, "title": "Building Amendment Bill", "subtitle": "First Reading"}
    code, payload, _ = run(["bill", "building amendment bill"], feed([DEBATE, bill]))
    assert code == 0 and [item["title"] for item in payload["data"]] == ["Building Amendment Bill"] and payload["complete"] is True
    code, payload, _ = run(["bill", "building amendment bill"], feed([bill] * 1000, total=1500))
    assert payload["complete"] is False and any("PARTIAL" in note for note in payload["warnings"])


def test_bounded_modes_keep_full_text() -> None:
    for argv in (["search", "tax", "--sittings", "1"], ["search", "TAX", "--date", "2026-09-23"]):
        code, payload, err = run(argv, feed())
        assert code == 0 and payload["data"][0]["text"] and payload["data"][0]["turns"], (argv, err)
    code, payload, _ = run(["speaker", "nicola willis", "--date", "2026-09-23"], feed())
    assert code == 0 and [turn["debate_id"] for turn in payload["data"]] == ["2026-09-23-finance"]


def test_bounded_speaker_requires_an_unambiguous_name() -> None:
    transcript = (TRANSCRIPT.replace("RYAN HAMILTON (National—Hamilton East)", "KATIE NIMON (National—Napier)")
                  .replace("Hon NICOLA WILLIS (Minister of Finance)", "CAMERON LUXTON (ACT)")
                  .replace("Rt Hon CHRIS HIPKINS", "CAMERON BREWER (National—Upper Harbour)"))
    for scope in (["--date", "2026-09-23"], ["--sittings", "1"]):
        code, _, err = run(["speaker", "Cameron", *scope], feed(transcript=transcript))
        assert code == 2 and "CAMERON LUXTON" in err["message"] and "CAMERON BREWER" in err["message"], err
        code, _, err = run(["speaker", "Napier", *scope], feed(transcript=transcript))
        assert code == 2 and "no MP matching" in err["message"], err
        code, payload, err = run(["speaker", "Cameron Luxton", *scope], feed(transcript=transcript))
        assert code == 0 and {turn["speaker"] for turn in payload["data"]} == {"CAMERON LUXTON"}, (payload, err)
        code, payload, err = run(["speaker", "Madam Speaker", *scope], feed(transcript=transcript))
        assert code == 0 and {turn["speaker"] for turn in payload["data"]} == {"SPEAKER"}, (payload, err)
    code, _, err = run(["speaker", "Smith", "--date", "2026-09-23"], feed())
    assert code == 2 and "matches 2 MPs" in err["message"], err


def test_quotes_titles_and_punctuation_do_not_hide_matches() -> None:
    day = ["--date", "2026-09-23"]
    want = run(["search", "finance", *day], feed())[1]["total"]
    assert want
    for query in ('"finance"', "\u201cFinance\u201d", '"minister of finance"', "finance minister"):
        code, payload, err = run(["search", query, *day], feed())
        assert code == 0 and payload["total"], (query, err)
    assert run(["search", '"finance minister of"', *day], feed())[1]["total"] == 0
    for name in ("Rt Hon Nicola Willis", "Nicola Willis MP", "Mrs Willis"):
        assert run(["speaker", name, *day], feed())[1]["total"] == 1, name
    for argv in (["speaker", "Nicola Wilis", *day], ["speaker", "Nicola Wilis", "--sittings", "1"]):
        code, _, err = run(argv, feed())
        assert code == 2 and "no MP matching" in err["message"], (argv, err)
    # Known, or a presiding officer, but silent that day: a real answer of none.
    for name in ("Craig Foss", "Madam Speaker"):
        code, payload, err = run(["speaker", name, *day], feed())
        assert code == 0, (name, err)
    bill = {**DEBATE, "title": "Children\u2019s Commissioner (2025\u201326) Bill"}
    code, payload, _ = run(["bill", "Children's Commissioner (2025-26) Bill"], feed([bill]))
    assert code == 0 and payload["total"] == 1, payload
    code, payload, _ = run(["bill", "Commissioner of Children Bill"], feed([bill]))
    assert payload["total"] == 0 and any("mention" in note for note in payload["warnings"]), payload["warnings"]


def test_invalid_input_never_reaches_the_network() -> None:
    offline = AssertionError("must not fetch")
    for argv in (["oral-questions", "--date", "../../etc"], ["search", "x", "--date", "2026-02-30"], ["search", "x", "--from", "yesterday"],
                 ["search", "x", "--from", "2026-02-02", "--to", "2026-01-01"], ["search", "x", "--date", "2026-09-23", "--from", "2026-01-01"],
                 ["search", " "], ["search", "x", "--parliament", "12"], ["search", "x", "--sittings", "21"], ["search", "x", "--limit", "0"],
                 ["debate", "finance"], ["search", "x", "--page", "0"]):
        code, _, err = run(argv, offline)
        assert code == 2 and err["error"] == "invalid_input", (argv, code, err)


def test_source_failures_are_never_empty_successes() -> None:
    latest = ["latest", "--date", "2026-09-23"]
    fetch = cli.nzfetch
    for argv, source, code, name in (
        (latest, fetch.FetchError("outbound URL host is not in the declared allowlist: validate.perfdrive.com"), 4, "blocked"),
        (latest, fetch.Blocked("bot-challenge interstitial"), 4, "blocked"),
        (latest, fetch.RateLimited("HTTP 429", retry_after="30"), 4, "rate_limited"),
        (latest, fetch.FetchError("HTTP 503 Service Unavailable"), 5, "source_unavailable"),
        (latest, "<html>Hansard - New Zealand Parliament</html>", 6, "source_schema_failure"),
        (latest, feed(daily=None), 2, "invalid_input"),  # the House did not sit
        (latest, feed(transcript=None), 6, "source_schema_failure"),
        (latest, feed(transcript="<html><p>Redesigned</p></html>"), 6, "source_schema_failure"),
        (latest, feed(transcript=TRANSCRIPT.replace("HpsBy", "New")), 6, "source_schema_failure"),
        (["latest"], lambda _u, _p: {"items": []}, 6, "source_schema_failure"),
        (["debate", "2026-09-23-nothing"], feed(), 2, "invalid_input"),
    ):
        got, _, err = run(argv, source)
        assert got == code and err["error"] == name, (argv, got, err)
    # An unknown publishing state is passed on, not called official.
    code, payload, _ = run(["latest"], feed(daily={**DAILY, "progress": "Draft"}))
    assert code == 0 and payload["data"][0]["transcript_status"] == "provisional"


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
