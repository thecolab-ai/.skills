#!/usr/bin/env python3
"""Verify year grouping, date ranges and timeline completeness."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli


def section(year, events):
    result = f"<h5>{year}</h5>"
    for label, paragraphs in events:
        text = "".join(f"<p>{line}</p>" for line in paragraphs)
        result += f'''<div class="cmp-timeline-ordered-item">
        <div class="cmp-timeline-ordered-item__title-ctn"><h3>{label}</h3></div>
        <div class="cmp-timeline-ordered-item__content-ctn">
        <div class="cmp-timeline__text">{text}
        <a href="/info">More info</a>. <i><a href="/ical-events/{year}/event.ics">Add to calendar</a></i>
        </div></div></div>'''
    return result + f'<a href="/all.ics">Add all {year} dates to calendar</a>'


def fixtures():
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    values = json.loads(sample.read_text(encoding="utf-8"))
    prefix = f'<html><link rel="canonical" href="{cli.URL}"><script>"dateModified": "2026-12-10"</script>'
    page = prefix + section(2026, values[:2]) + section(2027, values[2:]) + "</html>"

    def check(code, body=page, args=(), year=2026):
        reply = (body.encode(), "text/html", cli.URL) if isinstance(body, str) else body
        with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
                cli.nzfetch, "fetch_bytes", side_effect=[reply]):
            clock.now.return_value = datetime(year, 12, 12, tzinfo=cli.NZ)
            doc = cli.lookup([*args, "--json"])
        assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["source_url"] == cli.URL
        assert doc.get("error", {}).get("code", 0) == code, doc
        return doc

    result = check(0)
    assert result["meta"]["years"] == [2026, 2027] and not result["meta"]["partial"]
    a, b, c, d = result["results"]
    assert a["ended"] and a["end"] == "2026-12-11" and a["start"] == "2026-12-07"
    assert not b["ended"] and b["start"] == "2026-12-24" and b["end"] == "2027-01-04"
    assert c["event"].endswith("No sessions on Friday. Saturday included.") and c["end"] == d["end"]
    assert d["start"] == d["end"] and d["event"] == "Workshop."
    assert check(0, args=["--search", "FRIDAY", "--year", "2027"])["results"] == [c]
    assert check(0, year=2028)["meta"]["warnings"]
    for args in (["--year", "2024"], ["--year", "0"], ["--page", "2"], ["--search", ""], ["--search", "none"]):
        check(2, args=args)
    for old, new in (("7 -11 December", "31 April"), ("7 -11 December", "12 - 7 December"),
                     ('<h3>', '<h3 hidden>'), ("<p>", "<p style='text-decoration:line-through'>"),
                     ("Sample result release.", ""), ("2026/event", "2025/event")):
        altered = page.replace(old, new, 1)
        m = check(0, altered)["meta"]
        assert m["returned"] == 3 and m["partial"] and m["skipped_count"] == 1, (old, m)
        check(6, altered, ["--search", "result release"])
    duplicate = prefix + section(2026, values[:2] + values[:1]) + "</html>"
    assert check(0, duplicate)["meta"]["skipped_count"] == 2
    for bad in ("", page[:-10], page.replace("2026-12-10", "2030-01-01"), page.replace("Add all 2026", "Add all 2025"),
                page.replace("<h5>", "<h4>"), page.replace("</html>", '<a rel="next">Next</a></html>')):
        check(6, bad)
    check(4, cli.nzfetch.Blocked("challenge"))
    check(5, cli.nzfetch.FetchError("timeout"))
    assert check(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))["error"]["retry_after"] == "60"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture calendar entries and error cases")
    live = cli.lookup([])
    if live.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", live["error"]["message"])
    elif "error" in live:
        print("[FAIL]", live["error"]["message"])
        raise SystemExit(1)
    else:
        meta = live["meta"]
        assert meta["paging_complete"] and meta["returned"] + meta["skipped_count"] == meta["source_count"]
        assert all(r["start"] <= r["end"] for r in live["results"])
        print("[PASS] live timeline", meta["returned"], "skipped", meta["skipped_count"])
