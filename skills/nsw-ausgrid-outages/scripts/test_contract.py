#!/usr/bin/env python3
"""Check visible map events, ageing and errors offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FEED = json.loads((ROOT / "tests/fixtures/events.json").read_text())


def run(code, *args, feed=FEED, error=None, now="2026-12-23T09:31:00+00:00"):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli, "fetch_json", return_value=feed, side_effect=error):
        clock.now.return_value = datetime.fromisoformat(now)
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def restored_with_obsolete_estimate():
    feed = json.loads((ROOT / "tests/fixtures/beecroft.json").read_text())
    now = "2026-12-29T01:00:00+00:00"
    row, = run(0, "--suburb", "Beecroft", feed=feed, now=now)["results"]
    assert row["reported_status"] == "Restored" and row["customers"] == "31"
    assert row["restored_at"] == "2026-12-29T11:53:29+11:00"
    assert row["estimated_finish"] is None and not row["estimate_elapsed"]
    invalid = dict(feed[0], ActualRestoreTime="2026-12-29T00:39:59Z")
    run(6, feed=[invalid], now=now)


def fixtures():
    data = run(0)
    assert data["meta"]["source_events"] == 3 and data["meta"]["type_total"] == 2
    assert data["meta"]["latest_data"] == "2026-12-23T09:30:00+00:00"
    a, b = data["results"]
    assert a["estimate_elapsed"] and not a["estimated_finish"] and a["customers"] == "less than 10"
    assert b["restored_at"] == "2026-12-23T19:15:00+11:00" and b["customers"] == "10"
    assert run(0, "--suburb", "test")["results"] == [a]
    planned = run(0, "--type", "planned")["results"][0]
    assert planned["start"] == "2027-01-06T08:00:00+11:00" and planned["customers"] == "42"
    cancelled = {**FEED[2], "PowerStatus": "Cancelled"}
    assert run(0, "--type", "planned", feed=[cancelled])["results"][0]["estimated_finish"] is None
    detail = dict(cancelled, Cause="Pole upgrade", Reason="Bad weather")
    row, = run(0, "--type", "planned", feed=[detail])["results"]
    assert row["cause"] == "Pole upgrade" and row["reason"] == "Bad weather"
    assert row["estimated_finish"] is None and a["cause"] is None
    spaced = dict(detail, PowerStatus=" Cancelled ")
    assert run(0, "--type", "planned", feed=[spaced])["results"] == [row]
    for status in ("Delayed ", " Extended", "Restored "):
        run(6, feed=[dict(FEED[0], PowerStatus=status)])
    for bad in (dict(FEED[1], StartDateTime=None), dict(FEED[1], DelayInHours=1),
                dict(FEED[1], WhenUpdated="2027-01-01T10:00:00Z"), dict(FEED[1], Cause=[])):
        partial = run(0, feed=[bad, FEED[0]])
        assert partial["results"] == [a] and partial["meta"]["partial"]
        assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["type_total"] == 2
        assert partial["meta"]["skipped"][0]["suburbs"] == ["Second"]
        assert run(6, "--suburb", "Second", feed=[bad, FEED[0]])["meta"]["skipped_count"] == 1
        run(6, feed=[bad, FEED[2]])
    duplicates = run(0, feed=[None, *FEED, FEED[1]])
    assert duplicates["meta"]["skipped_count"] == 3 and duplicates["results"] == [a]
    assert duplicates["meta"]["skipped"][0]["row"] == 1
    with patch.object(cli, "fetch_json", return_value=[detail, None]), redirect_stdout(io.StringIO()) as out, \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:31:00+00:00")
        assert cli.main(["--type", "planned"]) == 0
        assert all(text in out.getvalue() for text in ("Pole upgrade", "Bad weather", "Skipped 1"))
    run(2, "--suburb", "Missing")
    run(2, "--suburb", "")
    run(6, feed=[])
    run(6, feed=[{k: FEED[2][k] for k in ("EventId", "OutageDisplayType", "WhenUpdated")}])
    for final, code in ((cli.URL.split("?")[0], 6), (cli.URL.replace("90", "1"), 6),
                        (cli.URL.replace("?", "/?"), 0)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(json.dumps(FEED[2:]).encode(), "", final)), \
                redirect_stdout(io.StringIO()):
            assert cli.main(["--json"]) == code
    assert run(0, feed=FEED[2:])["results"] == []
    # A broken planned record must neither certify an empty feed nor hide valid unplanned events.
    for change in ({"AffectedCustomers": -1}, {"EstRestTime": "invalid"}, {"StartDateTime": None}):
        broken = dict(FEED[2], **change)
        run(6, feed=[broken])
        assert run(0, feed=[FEED[0], broken])["results"] == [a]
    for bad in (FEED + FEED, {"next": "page2"}, [{"EventId": 2}]):
        run(6, feed=bad)
    old = {**FEED[0], "WhenUpdated": "2026-12-23T03:00:00Z"}
    assert "two hours old" in run(0, feed=[old])["meta"]["notice"]
    for change in ({"Area": []}, {"AffectedCustomers": -1},
                   {"WhenUpdated": "2026-12-24T11:00:00Z"}, {"DelayInHours": 1}, {"StartDateTime": None},
                   {"PowerStatus": "Restored"}, {"EstRestTime": "2026-12-23T08:00:00"}):
        run(6, feed=[{**FEED[0], **change}])
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(4, error=limited)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    restored_with_obsolete_estimate()
    print("[PASS] fixture event visibility, times, coverage and network errors")
