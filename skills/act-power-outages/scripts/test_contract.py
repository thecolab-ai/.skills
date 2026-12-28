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
FEED = (ROOT / "tests/fixtures/events.csv").read_text()


def run(code, *args, feed=FEED, error=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli, "fetch_page", return_value=feed, side_effect=error):
        clock.now.return_value = datetime.fromisoformat("2026-12-23T11:11:00+00:00")
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_distinct_ids():
    pair = FEED.replace("TEST1", "INC-123").replace("TEST2", "INC 123")
    assert len(run(0, feed=pair)["results"]) == 2
    assert run(0, "--incident", "inc-123", feed=pair)["results"][0]["affected_customers"] == 7
    assert run(0, "--incident", "INC 123", feed=pair)["results"][0]["affected_customers"] == 15
    run(2, "--incident", "inc–123", feed=pair)
    run(2, "--incident", "INC-123", "--suburb", "Sample", feed=pair)
    broken = pair.replace(",7,", ",-1,")
    run(6, "--incident", "inc-123", feed=broken)
    assert run(0, "--incident", "INC 123", feed=broken)["results"][0]["affected_customers"] == 15


def check_missing_actual():
    mixed = FEED.replace("planned,Completed", "unplanned,Investigating").replace(
        "12/23/2026 8:30:00 AM", "").replace("12/23/2026 12:30:00 PM", "")
    data = run(0, "--suburb", "Sample", feed=mixed)
    row, = data["results"]
    assert row["actual_start"] is None and row["planned_start"] == "2026-12-23T08:00:00+11:00"
    assert data["meta"]["latest_data"] == "2026-12-23T00:15:00+11:00"


def check_schedule():
    bad = FEED.replace("8:00:00 AM", "8:00:00 PM")
    assert run(0, feed=bad)["meta"]["skipped_records"] == ["row 3 (TEST2)"]


def fixtures():
    check_distinct_ids()
    check_missing_actual()
    check_schedule()
    run(2, "--page", "2")
    data = run(0)
    assert data["meta"]["total_events"] == 2 and data["meta"]["paging_complete"]
    assert data["meta"]["latest_data"] == "2026-12-23T12:30:00+11:00"
    a, b = data["results"]
    assert a["actual_end"] == "2026-12-23T00:15:00+11:00"
    assert a["planned_start"] is None and a["affected_customers"] == 7
    assert a["reason"] is None and b["reason"] == "Work"
    assert b["planned_start"] != b["actual_start"] and b["actual_end"] != b["expected_restoration"]
    assert run(0, "--suburb", "example north")["results"] == [b]
    assert run(0, "--suburb", "Example")["results"] == [a]
    run(2, "--suburb", "Missing")
    run(2, "--suburb", "")
    assert "over three days" in run(0, feed=FEED.replace("2026", "2025"))["meta"]["notice"]
    run(6, feed=FEED.splitlines()[0])
    empty = FEED.splitlines(keepends=True)[0]
    missing = run(0, "--suburb", "Example", feed=empty)
    assert missing["results"] == [] and "No outages listed" in missing["meta"]["notice"]
    with patch.object(cli, "fetch_page", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "No outages listed" in out.getvalue() and cli.URL in out.getvalue()
    run(6, feed=empty + "Service unavailable\n")
    for bad in ("", FEED[:-5], FEED.replace("Outage Id", "id"), FEED.replace("TEST1", "TEST2"),
                FEED.replace("2026", "2027"), FEED.replace("planned", "other")):
        run(6, feed=bad)
    by_id = FEED.replace("TEST1", "INC 123").replace("EXAMPLE,", "O'CONNOR,")
    event = run(0, "--incident", "inc–123", "--suburb", "“Ō’Connor”", feed=by_id)["results"]
    assert len(event) == 1 and event[0]["outage_id"] == "INC 123"
    run(2, "--incident", "123", feed=by_id)
    run(2, "--incident", " – ")
    run(2, "--incident", "INC 123", "--suburb", "Sample", feed=by_id)
    for broken in (FEED.replace(",7,", ",-1,"), FEED.replace("EXAMPLE,", "EXA\ufffdMPLE,"),
                   FEED.replace("12/22/2026", "12/22/2027"), FEED.replace("12/22/2026", "bad"),
                   FEED.replace("TEST1,", "TEST1,extra,"), FEED.replace("unplanned", "unknown")):
        partial = run(0, feed=broken)
        meta = partial["meta"]
        assert meta["skipped"] == 1 and meta["skipped_records"] == ["row 2 (TEST1)"]
        assert not meta["paging_complete"] and meta["total_events"] == 2
        assert partial["results"] == [b] and meta["latest_data"] == b["actual_end"]
        assert run(6, "--suburb", "Example", feed=broken)["meta"]["skipped"] == 1
    incomplete = FEED.replace("12/23/2026 12:30:00 PM", "")
    assert run(0, feed=incomplete)["results"] == [a]
    assert run(0, feed=FEED.replace("TEST1,", '"oops\nTEST1,'))["meta"]["skipped_records"] == ["row 2"]
    assert run(0, feed=FEED.replace("Work", '"A, B\nC"'))["results"][1]["reason"] == "A, B\nC"
    assert run(0, feed=FEED + FEED.splitlines(keepends=True)[1])["meta"]["skipped"] == 1
    planned = ",".join(cli.COLUMNS) + "\nP1,planned,Scheduled,01/22/2027 9:00:00 AM,,,,,15,SAMPLE,Work\n"
    upcoming = run(0, feed=planned)
    assert upcoming["results"][0]["actual_start"] is None and "latest_data" not in upcoming["meta"]
    run(6, feed=planned.replace("planned", "unplanned"))
    with patch.object(cli, "fetch_page", return_value=FEED.replace(",7,", ",-1,")), patch.object(
            cli, "datetime", wraps=datetime) as clock, redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T11:11:00+00:00")
        assert cli.main([]) == 0
    assert "Reason Work" in out.getvalue() and "Skipped 1: row 2 (TEST1)" in out.getvalue()
    overnight = FEED.replace("Completed", "Our crews are on their way").replace("12/23/2026 12:30:00 PM", "")
    active = run(0, "--incident", "TEST2", feed=overnight)["results"][0]
    assert active["actual_end"] is None and active["estimate_elapsed"] is True
    assert cli.local_time("05/20/2026 6:00:00 PM").isoformat().endswith("+10:00")
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(4, error=limited)["error"]["retry_after"] == "120"


def check_redirects():
    url = cli.URL
    alternate = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"sample", "text/plain", url)
        assert cli.fetch_page(url) == "sample"
        fetch.return_value = (FEED.encode().replace(b"EXAMPLE,", b"EXA\xffMPLE,"), "text/csv", url)
        damaged = cli.fetch_page(url)
        assert run(0, feed=damaged)["meta"]["skipped"] == 1
        for final in (alternate, url + "/other", url + "?page=2"):
            fetch.return_value = (b"sample", "text/plain", final)
            try:
                cli.fetch_page(url)
            except ValueError as exc:
                assert "Redirect" in str(exc)
            else:
                raise AssertionError("Accepted a different source")


if __name__ == "__main__":
    check_redirects()
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture event status, times, coverage and network errors")
