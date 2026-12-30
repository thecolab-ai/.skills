#!/usr/bin/env python3
"""Exercise the finder fixture and current live index."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

FILE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
SAMPLE = json.loads(FILE.read_text(encoding="utf-8"))
WHEN = datetime(2026, 12, 24, 1, tzinfo=cli.SYDNEY)


def invoke(*args, expected=0, responses=None):
    replies = [r if isinstance(r, Exception) else (json.dumps(r).encode(), "", cli.SEARCH)
               for r in responses or [SAMPLE]]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies) as fetch:
        data = cli.lookup(list(args) + ["--json"], WHEN)
    assert data.get("error", {}).get("code", 0) == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["results"] == []
    for i, call in enumerate(fetch.call_args_list):
        assert json.loads(call.kwargs["data"])["from"] == i * cli.SIZE
    return data


def fixtures():
    data = invoke()
    assert data["meta"]["total_windows"] == 4 and not data["meta"]["partial"]
    preschool, women, arts, rebate = data["results"]
    assert preschool["date_warning"] and preschool["finder_end"] == "2027-01-01T00:00:00+11:00"
    assert women["finder_end"] == "2027-01-13T17:00:00+11:00" and not women["date_warning"]
    assert arts["window"] == "upcoming" and arts["finder_start"] == "2027-02-01T09:00:00+11:00"
    assert rebate["ongoing"] and rebate["finder_end"] is None
    assert rebate["finder_start"] == "2018-10-01T09:00:00+10:00"
    print("[PASS] fixture: past, upcoming, ongoing, midnight and daylight saving")


def main():
    fixtures()
    data = cli.lookup(["--json"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live:", data["error"]["message"])
        return
    assert data["meta"]["paging_complete"], data.get("error")
    assert data["results"] or data["meta"]["total_grants"] == 0
    print("[PASS] live:", len(data["results"]), "windows, skipped", data["meta"]["skipped_count"])


if __name__ == "__main__":
    main()
