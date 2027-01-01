#!/usr/bin/env python3
"""Verify list cards and local time offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())["html"]


def invoke(code, response, *args, day="2026-12-24"):
    with patch.object(cli, "fetch_text") as fetch, redirect_stdout(io.StringIO()) as out, \
            patch.object(cli.nztime, "now", return_value=datetime.fromisoformat(day).replace(tzinfo=cli.nztime.NZ)):
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = response
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, SAMPLE, "--city", "ngamotu", "--month", "2027-03")
    assert data["meta"]["latest_data"] == "2026-12-22T12:31:22+00:00"
    row, = data["results"]
    assert row["starts_nz"] == "2027-03-14T12:00:00+13:00" and row["time_note"]
    winter = SAMPLE.replace("Sun, 14 Mar", "Mon, 14 Jun").replace("03-14", "06-14").replace("12:23", "12:00")
    second, = invoke(0, winter, "--query", "exam")["results"]
    assert second["starts_nz"] == "2027-06-14T12:00:00+12:00" and second["time_note"] is None


def check_composers_and_cards():
    sample = SAMPLE.replace('<div data-sort-schedule', '<div data-filter-composers="">Fisher; Saint-Saëns</div><div data-sort-schedule')
    row, = invoke(0, sample, "--query", "Saint Saens", "--city", "New Plymouth – Ngamotu")["results"]
    assert row["composers"] == "Fisher; Saint-Saëns"
    assert invoke(0, SAMPLE, "--city", "New Plymouth - Ngāmotu")["results"][0]["composers"] is None
    start = sample.index('<div class="performance-list-item')
    end = sample.index('<div id="performance-schedule-grid"')
    other = sample[start:end].replace("Example", "Another").replace("Sun,", "Mon,")
    combined = sample[:start] + other + sample[start:]
    data = invoke(0, combined, "--query", "Fisher")
    assert data["results"] == [row]
    assert data["meta"]["total"] == 2 and data["meta"]["skipped_count"] == 1
    assert data["meta"]["skipped"] == ["Another"]
    assert invoke(6, combined, "--query", "Another")["meta"]["skipped"] == ["Another"]
    for field in ("data-sort-schedule", "performance-list-card"):
        broken = combined.replace(field, "missing", 1)
        assert invoke(0, broken, "--city", "Ngāmotu")["results"] == [row]
    invoke(6, sample.replace("</html>", "<h1>Service unavailable</h1></html>"), "--query", "Example")


def check_optional_composer():
    for label in ("Fisher\ufffd", "<span>Fisher</span>"):
        sample = SAMPLE.replace('<div data-sort-schedule', f'<div data-filter-composers="">{label}</div><div data-sort-schedule')
        data = invoke(0, sample, "--query", "Example")
        assert data["results"][0]["composers"] is None
        assert "composer" in data["meta"]["warning"]
        invoke(6, sample, "--query", "Fisher")


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    for args in ([], ["--city", "new"], ["--month", "2027-14"], ["--query", " "], ["--page", "2"]):
        invoke(2, SAMPLE, *args)
    past = invoke(0, SAMPLE, "--query", "example", day="2027-03-15")
    assert "in the past" in past["meta"]["warning"]
    invoke(6, SAMPLE, "--query", "example", day="2026-12-20")
    for bad in ("", SAMPLE[:-7], SAMPLE.replace("Sun", "Sat"), SAMPLE.replace("data-sort-name", "title"),
                SAMPLE.replace("</html>", '<a rel="next"></a></html>'), SAMPLE.replace("data-sort-schedule", "old"),
                SAMPLE.replace("</html>", '<a rel = next href="/p/2">Next</a></html>')):
        invoke(6, bad, "--query", "example")
    invoke(4, cli.nzfetch.Blocked("403"), "--query", "example")
    invoke(5, cli.nzfetch.FetchError("unavailable"), "--query", "example")
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), "--query", "example")
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] display time, mismatched labels, expired schedule, DST, filters and failures")
    return 0


def check_empty():
    empty = SAMPLE.split('<div class="performance-list-item')[0] + "</div>" + SAMPLE[SAMPLE.index('<div id="performance-schedule-grid"'):]
    invoke(6, empty, "--city", "Wellington")
    invoke(6, SAMPLE.replace('id="performance-schedule-list"', 'id="performance-schedule-list" aria-busy="true"'),
           "--city", "Wellington")
    grid_card = '<div class="performance-grid-item w-dyn-item"></div>'
    paired = SAMPLE.replace('id="performance-schedule-grid">', 'id="performance-schedule-grid">' + grid_card)
    invoke(0, paired, "--query", "example")
    invoke(6, paired.replace(grid_card, grid_card * 2), "--query", "example")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(SAMPLE.encode(), "text/html", cli.URL + "/archive")):
        assert cli.lookup(["--query", "example"])["error"]["code"] == 6
    for bad in (SAMPLE.replace("performance-list-card", "event"),
                empty.replace("</div>", "Unavailable</div>", 1),
                empty.replace("</html>", "<a rel='next'></a></html>"),
                empty.replace('grid">', 'grid"><div class="performance-grid-item"></div>')):
        invoke(6, bad, "--query", "example")


if __name__ == "__main__":
    check_optional_composer()
    check_composers_and_cards()
    check_empty()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    raise SystemExit(main())
