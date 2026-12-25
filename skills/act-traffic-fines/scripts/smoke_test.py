#!/usr/bin/env python3
"""Check published ACT traffic aggregates and one daily report."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import assert_empty_text  # noqa: E402


def offline(responses, *args, period="2026-11-01"):
    with patch.object(cli, "fetch", side_effect=responses), patch.object(cli.time, "sleep"), \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        return cli.lookup([period, "--state", "nsw", *args])


def check_fixtures():
    replies = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    coverage, summary, rows = replies
    meta = offline(replies)["meta"]
    total = meta["matched_totals"]
    assert meta["paging_complete"] and meta["partial"] and meta["returned"] == 10
    assert (total["source_rows"], total["infringements"], total["missing_amount_rows"]) == (25, 68, 1)
    assert total["total_penalty_aud"] is None and total["known_penalty_aud"] == 38181
    mobile = offline(replies, "--match", "MoBiLe")["meta"]
    assert not mobile["partial"] and mobile["matched_totals"]["total_penalty_aud"] == 5095
    for amount in (None, 0):
        group = dict(rows[0], priced="1" if amount is not None else "0")
        if amount is None:
            del group["amount"]
        else:
            group["amount"] = str(amount)
        single = offline([coverage, [group], [group]])["meta"]
        assert single["matched_totals"]["known_penalty_aud"] == amount
        assert single["partial"] == (amount is None)
    for period in ("2026-02-31", "2026-00", "2000-01", "2027-01-01"):
        assert offline(replies, period=period)["error"]["code"] == 2
    for args in (("--match", "absent"), ("--match", " "), ("--camera", "'")):
        assert offline(replies, *args)["error"]["code"] == 2
    zero = {"records": "0", "priced": "0", "counted": "0"}
    empty = offline([coverage, [zero], []])
    assert empty["results"] == [] and "error" not in empty
    assert offline([coverage, [zero], rows])["error"]["code"] == 6
    none = offline([[zero], [zero], []])
    with patch.object(cli, "lookup", return_value=none):
        assert_empty_text(cli.main, [], "are unknown")
    assert none["results"] == [] and "error" not in none and "are unknown" in none["meta"]["note"]
    assert offline([[zero], summary, rows])["error"]["code"] == 6
    short = [dict(coverage[0], last_day=rows[0]["last_day"])]
    limited = offline([short, summary, rows], "--match", "mobile", period="2026-11")["meta"]
    assert limited["partial"] and len(limited["warnings"]) == 2
    assert limited["matched_totals"]["total_penalty_aud"] is None
    for broken in ([], rows[:-1], rows * 101, [dict(r, counted="") for r in rows]):
        assert offline([coverage, summary, broken])["error"]["code"] == 6
    for broken in (dict(rows[0], offence_description=""), dict(rows[0], counted="0"), rows[1]):
        data = offline([coverage, summary, [broken] + rows[1:]])
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] in (1, 2)
        assert not data["meta"]["paging_complete"] and len(data["results"]) >= 8
    for error, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                        (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        failure = offline([coverage, error])
        assert failure["error"]["code"] == code and not failure["results"]
        if isinstance(error, cli.nzfetch.RateLimited):
            assert failure["error"]["retry_after"] == "30"


def main():
    check_fixtures()
    print("[PASS] fixture totals, missing amounts, incomplete coverage, filters and outages")
    data = cli.lookup(["2026-11-01", "--state", "NSW"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"])
        return 1
    assert data["meta"]["paging_complete"] and data["results"]
    print("[PASS] live", data["meta"]["matched_totals"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
