#!/usr/bin/env python3
"""Exercise the CLI against trimmed listing markup with synthetic data."""
import json
from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_reedy_creek():
    article = (ROOT / "tests/fixtures/reedy-creek.html").read_text()
    now = datetime.fromisoformat("2026-12-29T17:00:00+10:00")
    row = cli.parse_alert(article, now)
    assert row["reference"] == "1001454895" and row["suburbs"] == ["Reedy Creek"]
    assert row["listed_window"] == "Tuesday 29 December 2026 04:00 PM - 06:00 PM"
    assert row["start"] == "2026-12-29T16:00+10:00" and row["end"] == "2026-12-29T18:00+10:00"
    for time in ("04:00 PM", "06:00 PM"):
        with TestCase().assertRaisesRegex(ValueError, "disagrees with date attributes"):
            cli.parse_alert(article.replace(time, "05:00 PM"), now)


def fixture_checks():
    first = (ROOT / "tests/fixtures/page.html").read_text(encoding="utf-8")
    second = (first.replace(' selected="selected"', '').replace('value="2"', 'selected="selected" value="2"')
              .replace("Example", "Another").replace("Test Street", "Test Lane"))
    with patch.object(cli, "fetch_page", side_effect=[first, second]) as fetch:
        data = cli.run(["--suburb", "another", "--json"])
        assert fetch.call_args.args[0] == cli.URL + "(pageindex=2)"
    meta = data["meta"]
    assert meta["total"] == 2 and meta["matched"] == 1 and meta["paging_complete"]
    assert meta["source_url"] == cli.URL and meta["retrieved_at"].endswith("Z")
    row, = data["results"]
    assert row["suburbs"] == ["Another", "Demo"] and row["streets"] == "Test Lane"
    assert row["reference"] == "000001" and row["street_number"] == "10"
    assert row["window_ended"] and row["end"] == "2020-12-24T01:45+10:00"
    assert row["message"] == "Another exception"
    recycled = first.replace("<strong>Suburb/s:", "<strong>Customers affected:</strong> Mill</div>"
                             "<div><strong>Recycled water zones:</strong> North</div><div><strong>Suburb/s:")
    with patch.object(cli, "fetch_page", side_effect=[recycled, second]):
        row, = cli.run(["--suburb", "Exámple"])["results"]
        assert row["message"] == "Customers affected: Mill | Recycled water zones: North | Example exception"
    for broken in ("", first, second.replace("2 Result", "3 Result"),
                   second.replace("</html>", ""),
                   second.replace("Test Lane", "Test Street").replace("Another", "Example")):
        with patch.object(cli, "fetch_page", side_effect=[first, broken]):
            failure = cli.run(["--json"])
            assert failure["error"]["code"] == 6 and failure["results"] == []
    with patch.object(cli, "fetch_page", side_effect=[first, second]):
        assert cli.run(["--suburb", "unknown"])["error"]["code"] == 2
    assert cli.run(["--bad", "--json"])["error"]["code"] == 2
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="45"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "fetch_page", side_effect=exc):
            failure = cli.run(["--json"])
            assert failure["error"]["code"] == code and failure["results"] == []
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "45"


def check_empty():
    import io
    from contextlib import redirect_stdout
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    first = (ROOT / "tests/fixtures/page.html").read_text()
    filtered = empty.replace('id="ctl10_ctl00_ctl01"', 'value="zzqxv918381" id="ctl10_ctl00_ctl01"')
    with patch.object(cli, "fetch_page", return_value=empty.replace('id="ctl10_ctl00_ctl01"', 'value = ""')):
        assert cli.run([])["meta"]["total"] == 0
    for replies in ([filtered], [empty.replace("sc-search-box", "changed")],
                    [empty.replace(' value="GC', ' value="Other" data-value="GC')],
                    [first, empty], [empty.replace("No results found", "Temporarily unavailable")],
                    [empty.replace("GC Alert Water,", "GC Alert Road,")], [empty + first], [""]):
        with patch.object(cli, "fetch_page", side_effect=replies):
            assert cli.run([])["error"]["code"] == 6
    for flags in (["--json"], []):
        args = [] + flags
        with patch.object(cli.sys, "argv", ["cli.py", *args]), patch.object(cli, "fetch_page", return_value=empty), redirect_stdout(io.StringIO()) as out:
            status = cli.main()
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


def check_redirects():
    from unittest import TestCase
    url = cli.URL + "(pageindex=2)"
    equivalent = url.replace("%20", "+").replace("%2C", "%2c")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', equivalent)):
        assert cli.fetch_page(url) == "page"
    for target in (cli.URL, cli.URL.partition("?")[0]):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', target)):
            with TestCase().assertRaises(ValueError):
                cli.fetch_page(url)


def check_notices():
    import io
    from contextlib import redirect_stdout

    first = (ROOT / "tests/fixtures/page.html").read_text()
    second = (first.replace(' selected="selected"', '').replace('value="2"', 'selected="selected" value="2"')
              .replace("Example", "Another").replace("Test Street", "Test Lane"))
    with patch.object(cli, "fetch_page", side_effect=[first, second]):
        data = cli.run(["--suburb", "demo", "--street", "“Tēst–Lane”", "--reference", "000001"])
        assert data["meta"]["matched"] == 1 and data["results"][0]["streets"] == "Test Lane"
    with patch.object(cli, "fetch_page", side_effect=[first, second]):
        assert cli.run(["--reference", "‘000001’"])["meta"]["matched"] == 2
    with patch.object(cli, "fetch_page", side_effect=[first, second]):
        assert cli.run(["--reference", "1"])["error"]["code"] == 2
    same_day = (second.replace("Thursday 24 December 2020 01:45 AM", "10:15 PM")
                .replace("data-end-day='24'", "data-end-day='23'")
                .replace("data-end-hour='01'", "data-end-hour='22'")
                .replace("data-end-mins='45'", "data-end-mins='15'"))
    with patch.object(cli, "fetch_page", side_effect=[first, same_day]):
        assert cli.run(["--suburb", "Another"])["results"][0]["end"] == "2020-12-23T22:15+10:00"
    link = next(line for line in first.splitlines() if "Show on map" in line)
    with patch.object(cli, "fetch_page", side_effect=[first, second.replace(link, "")]) as fetch:
        a, b = cli.run([])["results"]
        assert fetch.call_count == 2
        assert a["map_url"] == link.split('"')[1].replace(" ", "%20") and "map_url" not in b
    for changed in (first.replace("google.com", "google.com.invalid"), first.replace("153.42", "153.42&extra=1"),
                    first.replace(link, link * 2)):
        with patch.object(cli, "fetch_page", side_effect=[changed, second]):
            assert "map_url" not in cli.run([])["results"][0]
    with patch.object(cli.sys, "argv", ["cli.py"]), redirect_stdout(io.StringIO()) as out, \
            patch.object(cli, "fetch_page", side_effect=[first, second.replace("000001", "")]):
        assert cli.main() == 0
    assert "Skipped 1" in out.getvalue() and "Another" in out.getvalue() and a["map_url"] in out.getvalue()
    for key in ("--street", "--reference"):
        with patch.object(cli, "fetch_page") as fetch:
            assert cli.run([key, " ’ "])["error"]["code"] == 2
            fetch.assert_not_called()
    for broken in (second.replace("Street number:", "Unit:"),
                   second.replace("08:45 PM", "09:45 PM"),
                   same_day.replace("10:15 PM", "10:45 PM"),
                   second.replace("data-end-day='24'", "data-end-day='25'"),
                   second.replace("Test Lane", "<del>Wrong St</del>Test Lane"),
                   second.replace("Test Lane", "<span hidden>Wrong St</span>Test Lane"),
                   second.replace("2020'", "0000'"), second.replace("2020'", "99999999999999999999'"),
                   second.replace("Test Lane", "\ufffd"), second.replace("000001", ""),
                   second.replace("Test Lane", "&#xfffd;")):
        with patch.object(cli, "fetch_page", side_effect=[first, broken]):
            doc = cli.run([])
            m = doc["meta"]
            assert m["partial"] and m["skipped_count"] == m["matched"] == 1 and m["total"] == 2
            assert m["skipped"][0]["page"] == 2 and "Another" in m["skipped"][0]["title"]
            assert doc["results"][0]["streets"] == "Test Street"
        with patch.object(cli, "fetch_page", side_effect=[first, broken]):
            miss = cli.run(["--suburb", "Another"])
            assert miss["error"]["code"] == 6 and miss["meta"]["skipped_count"] == 1
    with patch.object(cli, "fetch_page", side_effect=[first.replace("000001", ""), second.replace("000001", "")]):
        assert cli.run([])["error"]["code"] == 6
    for changed in (first.replace("Water, Sewerage", "Roads"), first.replace("ContentTypeFilterInput", "removed"),
                    first.replace(' value="GC', ' value="Other" data-value="GC')):
        with patch.object(cli, "fetch_page", side_effect=[changed, second]):
            assert cli.run([])["error"]["code"] == 6


if __name__ == "__main__":
    check_reedy_creek()
    check_notices()
    check_redirects()
    check_empty()
    report = audit_skill(ROOT)
    fixture_checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
