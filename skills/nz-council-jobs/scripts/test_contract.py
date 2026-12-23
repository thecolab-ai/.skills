#!/usr/bin/env python3
"""Exercise the LGJobs feed and vacancy count offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FEED = (ROOT / "tests/fixtures/listings.xml").read_text(encoding="utf-8")
BOARD = ('<strong>3 Vacancies</strong><h2><a href="/job/building-review-officer/waikato-district/53018">'
         'Building Review Officer</a></h2></html>')


def run(*args, feed=FEED, board=BOARD, code=0, failure=None, today=cli.date(2027, 1, 13)):
    output = io.StringIO()
    with patch.object(cli, "datetime") as clock, redirect_stdout(output), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=failure or [feed, board]):
        clock.now.return_value.date.return_value = today
        result = cli.main(["find", *args, "--json"])
    data = json.loads(output.getvalue())
    assert result == code, data
    assert data["meta"]["source_url"] == cli.FEED and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    jobs = run()
    assert jobs["meta"]["board_total"] == 3 and jobs["meta"]["paging_complete"]
    last = jobs["results"][-1]
    assert last["closing_date_passed"] and last["url"].endswith("/invercargill-city/52986")
    assert last["url"].startswith(cli.ROOT)
    selected = run("--location", "waikato district", "--title", "review", "--job-type", "permanent full time")
    row, = selected["results"]
    assert row["closing_date"] == "2027-01-13" and not row["closing_date_passed"]
    for flag in ("--location", "--title", "--job-type"):
        run(flag, "missing", code=2)
    for feed in ("", FEED[:-20], FEED.replace("closingDate", "close"), FEED.replace("53012", "53018"),
                 FEED.replace("2027-01-20", "2027-02-31")):
        run(feed=feed, code=6)
    run(board=BOARD.replace("3 Vacancies", "4 Vacancies"), code=6)
    run(board=BOARD.replace("53018", "99999"), code=6)
    run(today=cli.date(2028, 1, 1), code=6)
    run(failure=cli.nzfetch.Blocked("403"), code=4)
    run(failure=cli.nzfetch.FetchError("unavailable"), code=5)
    limited = run(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), code=4)
    assert limited["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
