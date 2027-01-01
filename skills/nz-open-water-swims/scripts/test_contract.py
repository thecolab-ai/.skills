#!/usr/bin/env python3
"""Replay two trimmed calendar pages, including missing distances."""
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

ROOT = Path(__file__).resolve().parents[1]
PAGES = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())


class Clock(datetime):
    @classmethod
    def now(cls, tz):
        return cls(2026, 12, 27, 8, tzinfo=tz)


def check(*args, pages=PAGES, code=0, redirects=None):
    replies = iter(pages) if isinstance(pages, list) else iter([pages])

    def reply(url, **kwargs):
        page = next(replies)
        if isinstance(page, Exception):
            raise page
        return json.dumps(page).encode(), "application/json", (redirects or {}).get(url, url)

    with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply) as fetch:
        doc = cli.lookup([*args])
    if fetch.call_count > 1:
        assert fetch.call_args.args[0] == cli.API + "?season=2026&offset=3"
    assert doc["meta"]["source_url"] and doc["meta"]["retrieved_at"].endswith("Z")
    assert doc.get("error", {}).get("code", 0) == code, doc
    if code:
        assert not doc["results"]
    return doc


def fixtures():
    doc = check()
    assert doc["meta"]["partial"] and doc["meta"]["pages"] == 2 and doc["meta"]["returned"] == 5
    orewa, backup, empty, odd, final = doc["results"]
    assert orewa["date_passed"] and backup["backup_label"] and backup["event_status"] == "EventScheduled"
    assert empty["distances_text"] is None and empty["warnings"]
    assert odd["distances_text"].startswith("3.km") and odd["warnings"]
    assert check("--search", "orewa", "--month", "2026-10")["results"] == [orewa]
    assert check("--search", "Round the rock")["results"] == [final] and not final["date_passed"]


def tests():
    fixtures()
    variants = deepcopy(PAGES)
    event = variants[0]["events"][0]
    event.update(name="Ōrewa – Back up date", calendar_url=event["url"] + "/calendar.ics")
    variants[0]["events"][1]["calendar_url"] = event["calendar_url"]  # different event
    assert check("--search", "Back u", pages=variants)["results"][0]["name"] == event["name"]
    for term in ("backup", "back–up", "back up"):
        a, b = check("--search", term, pages=variants)["results"]
        assert a["backup_label"] and b["backup_label"]
        assert a["calendar_url"] == event["calendar_url"] and b["calendar_url"] is None
    event["name"] = "Ōrewa – Back‑up date"
    assert check("--search", "Orewa backup", pages=variants)["results"][0]["backup_label"]
    check("--month", "2027-13", pages=[], code=2)
    check("--search", "\u0304", pages=[], code=2)
    check("--search", "Missing", code=2)
    first, last = PAGES
    for changes in (dict(cache_is_stale=True), dict(cache_fetched_at="2025-01-01T00:00:00Z")):
        assert "Stale" in check(pages=[dict(page, **changes) for page in PAGES])["meta"]["note"]
    for changes in (dict(cache_fetched_at="2028-01-01T00:00:00Z"), dict(next_offset=None), dict(events=[])):
        check(pages=[dict(first, **changes)], code=6)
    for page in [None, [], {}, first, dict(last, total=4), dict(last, events=last["events"][:1]),
                 dict(last, cache_fetched_at="2026-12-23T14:51:00Z")]:
        check(pages=[first, page], code=6)
    for change in (dict(date="2026-11-31"), dict(url="bad"), dict(name=""), dict(timezone="Australia/Sydney")):
        pages = deepcopy(PAGES)
        pages[0]["events"][0].update(change)
        m = check(pages=pages)["meta"]
        assert m["returned"] == 4 and m["skipped_count"] == 1 and m["partial"] and m["skipped"][0].startswith("record 1")
    pages = deepcopy(PAGES)
    pages[0]["events"][0].update(slug="", url="https://oceanswims.nz/2026/")
    assert check(pages=pages)["results"][0]["warnings"] == ["Season link only"]
    pages[0]["events"][1] = pages[0]["events"][0]
    assert check(pages=pages)["meta"]["skipped_count"] == 1
    check(pages=cli.nzfetch.Blocked("403"), code=4)
    check(pages=[first, cli.nzfetch.FetchError("timeout")], code=5)
    limited = check(pages=cli.nzfetch.RateLimited("429", retry_after="45"), code=4)
    assert limited["error"]["retry_after"] == "45"


def check_empty():
    import io
    from contextlib import redirect_stdout
    empty = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    reply = json.dumps(empty).encode(), "application/json", cli.API + "/"
    for flags in (["--json"], []):
        args = [] + flags
        with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), \
                redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    ambiguous = json.dumps(empty).replace('"total": 0', '"total": 1, "total": 0').encode()
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(ambiguous, "application/json", cli.API)):
        assert cli.lookup([]).get("error", {}).get("code") == 6
    check(pages=[dict(empty, next_offset=3)], code=6)
    check(pages=[dict(empty, error="offline")], code=6)
    check(pages=[empty], code=6, redirects={cli.API: cli.API + "?from=2027-12-01"})
    second = cli.API + "?season=2026&offset=3"
    check(redirects={second: cli.API + "/?offset=3&season=2026"})
    check(redirects={second: cli.API}, code=6)
    check(redirects={second: cli.API + "?offset=3"}, code=6)


if __name__ == "__main__":
    check_empty()
    import nztime
    assert cli.nztime.NZ.utcoffset(cli.datetime(2027, 1, 1)).total_seconds() == 13 * 3600
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    tests()
    raise SystemExit(run_contract_test(ROOT))
