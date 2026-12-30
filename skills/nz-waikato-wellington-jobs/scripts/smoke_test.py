#!/usr/bin/env python3
"""Check a trimmed careers feed and one live university board."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
LIST, DETAIL = SAMPLE["listing"], SAMPLE["detail"]
DAY = datetime(2026, 12, 24, tzinfo=cli.NZ)


def feed(item):
    return dict(items=[item], count=1, hasMore=False, offset=0)


def run(*args, pages=(LIST,)):
    replies = [x if isinstance(x, Exception) else feed(x) for x in pages]
    with patch.object(cli, "read_source", side_effect=replies) as request:
        data = cli.lookup(["wellington", *args], DAY)
        assert request.call_count == len(replies)
        return data


def fixtures():
    result = run()
    assert result["meta"]["total"] == 2 and result["meta"]["paging_complete"]
    assert result["meta"]["retrieved_at"].endswith("Z") and not result["meta"]["partial"]
    assert result["results"][0]["posting_end_date"] is None
    assert run("--find", "PUKENGA")["results"] == result["results"][:1]
    row, = run("--id", "4567", pages=(LIST, DETAIL))["results"]
    assert row["posting_ends_at_nz"] == "2027-02-15T23:55:00+13:00"
    assert row["schedule"] == "Full time" and row["workplace"] == "On-site"
    assert row["url"].endswith("/CX_1/job/4567")


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: missing list end, Māori title and NZ posting time")
    result = cli.lookup(["wellington"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5) or (error["code"] == 2 and result["meta"].get("total") == 0):
            print("[SKIP]", error["message"])
        else:
            print("[FAIL]", error["message"])
            raise SystemExit(1)
    else:
        meta = result["meta"]
        assert meta["paging_complete"] and meta["returned"] + meta["skipped_count"] == meta["total"]
        print("[PASS] live Wellington listings", meta["returned"], "skipped", meta["skipped_count"])
