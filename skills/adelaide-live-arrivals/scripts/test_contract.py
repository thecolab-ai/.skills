#!/usr/bin/env python3
"""Offline tests for complete, malformed and stale GTFS Realtime messages."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, NOW, fixtures

STOP = ("--stop-id", "6665")


def check(code, *argv, feed=SAMPLE, now=NOW, failure=None):
    out = io.StringIO()
    with patch.object(cli, "time") as clock, patch.object(
        cli.nzfetch, "fetch_text", return_value=feed, side_effect=failure
    ), redirect_stdout(out):
        clock.time.return_value = now
        assert cli.main([*argv, "--json"]) == code, out.getvalue()[:360]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    sentinel = SAMPLE.replace("stop_sequence: 23", "stop_sequence: 999", 1)
    trips = check(0, "--route", "GAWC", feed=sentinel, now=1798026424)
    assert [r["stop_sequence"] for r in trips["results"]] == [24, 999]
    assert check(0, "--route", "GAWC", feed=sentinel)["meta"]["skipped_count"] == 0
    reversed_times = sentinel.replace("1798026568", "1798026420", 1)
    assert check(0, *STOP, feed=reversed_times)["meta"]["skipped_count"] == 1
    conflict = SAMPLE.replace("1798026551", "1798026450")
    bel = check(0, "--route", "BEL", feed=conflict)
    assert bel["meta"]["returned"] == 5 and "conflict" in bel["meta"]["warning"]
    assert sorted(r["stop_sequence"] for r in bel["results"] if r.get("arrival_conflict")) == [11, 12]
    assert check(0, "--stop-id", "101629", feed=conflict)["results"][0]["arrival_conflict"]
    first = "entity {" + SAMPLE.split("entity {")[1]
    duplicate = check(0, *STOP, feed=SAMPLE + first)
    assert duplicate["meta"]["total"] == 7 and duplicate["meta"]["skipped_count"] == 1
    ambiguous = check(0, *STOP, feed=SAMPLE + first.replace("1798026568", "1798026560"))
    assert ambiguous["meta"]["skipped_count"] == 2 and ambiguous["meta"]["total"] == 5
    result = check(0, *STOP, "--route", "bel")
    row, = result["results"]
    assert result["meta"]["latest_data"] == "2026-12-23T22:17:06+10:30"
    assert result["meta"]["partial"] and result["meta"]["feed_age_seconds"] == 4
    assert row["trip_id"] == "683699" and row["trip_age_seconds"] == 5
    assert check(0, "--route", "GAWC")["meta"]["returned"] == 2
    check(2)
    check(2, "--route", "GA")
    check(2, "--stop-id", "6683")  # already passed
    check(2, "--stop-id", "unknown")
    header = SAMPLE.split("entity {", 1)[0]
    for query in (STOP, ("--route", "NOTAROUTE")):
        empty = check(0, *query, feed=header)
        assert empty["results"] == [] and "unknown" in empty["meta"]["warning"]
        assert all(empty["meta"][key] == 0 for key in ("total", "returned", "feed_trips", "skipped_count"))
    check(6, *STOP, feed=header, now=1798026517)
    check(6, *STOP, feed=header.replace("FULL_DATASET", "DIFFERENTIAL"))
    for before, after in (
        ("SCHEDULED", "CANCELED"), ("SCHEDULED", "ADDED"),
        ('stop_id: "6683"', 'stop_id: "6683" schedule_relationship: SKIPPED'),
        ("arrival", "departure"), ("timestamp: 1798026425", "timestamp: 1798026339"),
        ("stop_sequence: 24", "stop_sequence: 23"), ("stop_id", "other"),
    ):
        mixed = SAMPLE.replace(before, after, 1)
        result = check(0, *STOP, feed=mixed)
        meta = result["meta"]
        assert meta["partial"] and meta["feed_trips"] == 2 and meta["skipped_count"] == 1
        assert meta["skipped"][0]["entity_id"] == "T10861894034" and meta["skipped"][0]["reason"]
        assert meta["total"] == 5 and meta["returned"] == 1 and result["results"] == [row]
        # The skipped update is the GAWC train, so nothing found there is not an answer.
        missing = check(6, "--route", "GAWC", feed=mixed)
        assert "may match" in missing["error"]["message"] and missing["meta"]["skipped_count"] == 1
        check(2, "--route", "NOTAROUTE", feed=mixed)
    both = SAMPLE.replace('stop_id: "6665"', 'departure { time: 1798027000 } stop_id: "6665"', 1)
    assert check(0, *STOP, feed=both)["results"][0]["arrival_epoch"] == 1798026928
    check(0, *STOP, now=1798026515)
    check(6, *STOP, now=1798026516)  # trip stale, header still fresh
    check(6, *STOP, now=1798026517)
    check(6, *STOP, now=1798026420)
    for bad in ("", SAMPLE[:-6], SAMPLE.replace("FULL_DATASET", "DIFFERENTIAL"),
                SAMPLE.replace("SCHEDULED", "CANCELED"), SAMPLE.replace("arrival", "departure"),
                SAMPLE.replace("stop_id", "other"), SAMPLE.replace("1798026425", "1798026427"),
                SAMPLE.replace("683699", "1086189"), SAMPLE.replace("20261223", "20260623")):
        check(6, *STOP, feed=bad)
    check(4, *STOP, failure=cli.nzfetch.Blocked("403"))
    check(5, *STOP, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, *STOP, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
