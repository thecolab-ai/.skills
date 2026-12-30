"""Offline timetable edge cases and a live Hamilton Pools check."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/lanes.html"


def invoke(page, *args, code=0, hour=4, day=1):
    out = io.StringIO()
    with patch.object(cli, "now", return_value=datetime(2026, 7, day, hour, 10, tzinfo=cli.NZ)), \
            patch.object(cli, "fetch_page", side_effect=[page]), redirect_stdout(out):
        assert cli.main(["waterworld", *args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].endswith("/5") and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_fixtures():
    page = SAMPLE.read_text(encoding="utf-8")
    data = invoke(page)
    m, rows = data["meta"], data["results"]
    assert m["date"] == "2026-07-01" and m["latest_data"].endswith("+12:00")
    assert m["returned"] == m["total"] == len(rows) == 4 and m["paging_complete"] and not m["partial"]
    assert [row["time"] for row in rows] == ["06:00", "06:15", "12:00", "17:00"]
    assert [row["spaces_left"] for row in rows] == [1, 0, 2, 0]
    assert invoke(page, "--time", "06:00", "--date", "tomorrow")["results"][0]["spaces_left"] == 0
    assert invoke(page, "--pool", "sample pool", "--date", "2026-07-07")["results"][0]["spaces_left"] == 3
    assert invoke(page, "--time", "20:30")["meta"]["no_match"]
    counts = "[1,0,2,2,1,1,3]"
    for value in ("[0]", "null", counts.replace("1,", "null,", 1), counts.replace("1,", "false,", 1),
                  counts.replace("1,", "-1,", 1), counts + ",&quot;6:00 AM&quot;:" + counts):
        partial = invoke(page.replace(counts, value))
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["results"] == rows[1:] and "06:00" in partial["meta"]["skipped"][0]
    invoke(page.replace(counts, "[1]"), "--time", "06:00", code=6)
    assert invoke(page.replace(counts, "[1,null,2,2,1,1,3]"))["results"] == rows
    for args in (("--date", "2026-07-08"), ("--date", "Sun"), ("--pool", "Unknown"),
                 ("--time", "6:00"), ("--time", "24:00")):
        invoke(page, *args, code=2)
    for bad in ("", page[:-10], page + '<a rel="next">', page.replace("2026-07-04", "2026-07-05"),
                page.replace("Waterworld", "Gallagher"), page.replace("Wednesday", "Sunday"),
                page.replace(":items", ":old"), page.replace("2026-07-01", "2025-07-01"), page + page):
        invoke(bad, code=6)
    assert "Stale" in invoke(page, hour=6)["meta"]["note"]
    invoke(cli.nzfetch.Blocked("403"), code=4)
    invoke(cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(cli.nzfetch.RateLimited("429", retry_after="50"), code=4)
    assert limited["error"]["retry_after"] == "50"


def main():
    check_fixtures()
    print("[PASS] fixture week, filters, zero, damaged cells and stale data")
    data = cli.lookup(["waterworld"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert "error" not in data and not data["meta"]["partial"] and data["results"], data.get("error")
    print("[PASS] live Waterworld", data["meta"]["date"], len(data["results"]), "slots")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
