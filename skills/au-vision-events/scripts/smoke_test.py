#!/usr/bin/env python3
"""Check paging, overlap, timing notes and access errors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FILES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    page = (FILES / "events.html").read_text(encoding="utf-8")
    detail = (FILES / "event.html").read_text(encoding="utf-8")
    repeated = page.replace("1 - 1", "2 - 2")
    last = repeated.replace("06 May", "07 May").replace("05-06", "05-07")

    def read(*args, pages=(page, last)):
        with patch.object(cli, "fetch_text", side_effect=pages):
            return invoke(*args)

    code, data = read("--search", "audio")
    assert not code and data["meta"]["pages"] == 2 and not data["meta"]["partial"]
    first, second = data["results"]
    assert first["title"] == "Example + tactile tour" and first["time"] == "06:00pm-08:00pm"
    assert read("--date", "2027-05-07")[1]["results"] == [second]
    for args in (("--date", "2027-02-29"), ("--date", "2028-05-01"), ("--search", "missing"),
                 ("--search", " "), ("--event", "../"), ("--event", "2027-05-01/unknown")):
        assert read(*args)[0] == 2
    for old, new in (("06 May", "36 May"), ("06:00pm", "60:00pm"), ("event-state", "state"),
                     ("<div class", "<div hidden class"), ("Southbank", "<del>Southbank</del>")):
        code, data = read(pages=(page.replace(old, new, 1), last))
        assert not code and data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["results"] == [second]
    code, data = read(pages=(page, repeated))
    assert not code and data["meta"]["partial"] and data["results"] == [first]
    for pages in ((page, page), (page, last[:-10]), (page, last.replace("of 2", "of 3")),
                  (page.replace("?page=1", "?page=0"),), (page, last.replace("?page=1", "?page=2"))):
        assert read(pages=pages)[0] == 6
    for value, warn in [("May 6", False), ("August 6", True)]:
        code, data = read("--event", first["event"], pages=(page, last, detail.replace("May 6", value)))
        row, = data["results"]
        assert bool(row["warning"]) == warn and row["timing_notes"] == [value + ", tour at 6pm"]
        assert row["booking_note"] == "Call the theatre. Ask for audio description."
    for old, new in (("06 May", "07 May"), ("06:00pm", "06:15pm"), ("<h3", "<h3 hidden")):
        assert read("--event", first["event"], pages=(page, last, detail.replace(old, new)))[0] == 6
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("503"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        code, data = read(pages=(page, exc))
        assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: dates, time labels, partial results and access errors")
    code, data = invoke()
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    m = data["meta"]
    assert m["returned"] + m["skipped_count"] == m["total"]
    print(f"[PASS] live: {m['returned']} events, {m['skipped_count']} skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
