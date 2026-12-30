#!/usr/bin/env python3
"""Offline RSS, filtering and failure checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
XML = (ROOT / "tests/fixtures/feed.xml").read_text(encoding="utf-8")


def invoke(code, response, *args):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = (response.encode(), "application/rss+xml", cli.SOURCE)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, XML)
    recent, first = data["results"]
    assert recent["episode"] is None and data["meta"]["latest_data"] == "2026-09-06T00:00:00+12:00"
    assert first["published"] == "2019-01-02T23:17:00+13:00" and first["duration_hms"] == "0:13:21"
    assert data["meta"]["paging_complete"] and data["meta"]["feed_total"] == 2
    r, = invoke(0, XML, "--query", "totaranui")["results"]
    assert r["matched_fields"] == ["description"]
    parts = XML.replace(">1</itunes:episode>", ">1.1</itunes:episode>").replace(
        "24:29", "1:01:08").replace("</description>", "</description><itunes:episode>1.2</itunes:episode>", 1)
    assert invoke(0, parts, "--episode", "1")["meta"]["returned"] == 2
    second, = invoke(0, parts, "--episode", "1.2")["results"]
    assert second["duration_hms"] == "1:01:08"
    invoke(6, parts.replace("1.2<", "1.3<"), "--episode", "1")


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    intro = XML.replace("My Birb of the Year 2026", "0 – What is this?").replace(
        "24:29</itunes:duration>", "24:29</itunes:duration><itunes:explicit>false</itunes:explicit>")
    zero, = invoke(0, intro, "--episode", "0")["results"]
    assert zero["episode"] is None and zero["explicit"] is False
    assert invoke(0, intro, "--unnumbered")["results"] == [zero]
    assert invoke(0, XML, "--unnumbered")["results"][0]["explicit"] is None
    invoke(2, intro, "--episode", "1", "--unnumbered")
    with patch.object(cli, "lookup", return_value=invoke(0, intro)), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
        assert "Feed explicit flag False" in out.getvalue()
    for bad in (XML.replace("2019", "2099"), XML.replace("24:29", "24:93"),
                XML.replace("example/media", "first/media"), XML.replace("first/media", "first/bad"),
                XML.replace(">1</itunes", ">?</itunes")):
        data = invoke(0, bad)
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1
        assert meta["feed_total"] == 2 and meta["returned"] == 1
        expected = "My Birb" if data["results"][0]["episode"] else "The Land"
        assert expected in meta["skipped"][0] and expected in meta["warning"]
        assert invoke(6, bad, "--query", "missing")["meta"]["skipped"] == meta["skipped"]
    invoke(6, XML.replace("2019", "2099"), "--episode", "1")
    unreadable = invoke(6, XML.replace("itunes:duration", "length"))
    assert unreadable["meta"]["feed_total"] == unreadable["meta"]["skipped_count"] == 2
    assert len(unreadable["meta"]["skipped"]) == 2
    # A broken entry must not reserve the episode number of a readable copy.
    damaged = XML.replace("24:29", "24:93").replace(
        "</description>", "</description><itunes:episode>1</itunes:episode>", 1)
    repaired = invoke(0, damaged, "--episode", "1")
    assert repaired["meta"]["skipped_count"] == 1
    assert repaired["results"][0]["title"] == "1 – The Land Time Forgot"
    for flags, expected in (("  true ", True), ("false</itunes:explicit><itunes:explicit>true", None)):
        flagged = intro.replace("false</itunes:explicit>", flags + "</itunes:explicit>")
        assert invoke(0, flagged, "--episode", "0")["results"][0]["explicit"] is expected
    for flag, value in (("--query", "absent"), ("--episode", "2"), ("--episode", "0"),
                        ("--episode", "1.0"), ("--query", " "), ("--page", "2")):
        invoke(2, XML, flag, value)
    for bad in ("", XML[:-30], XML.replace("itunes:duration", "length"),
                XML.replace(">1</itunes", ">2</itunes"), XML.replace("sphinx.", "unknown."),
                XML.replace("<channel>", '<channel><link rel="next"/>')):
        invoke(6, bad)
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] feed dates, parts, durations, invalid and blocked responses")
    return 0


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

def check_empty_results():
    empty = (ROOT / "tests/fixtures/channel.xml").read_text()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (empty.encode(), "application/rss+xml", cli.SOURCE + "/")
        assert cli.lookup([])["meta"]["feed_total"] == 0
        fetch.return_value = (empty.encode(), "application/rss+xml", cli.SOURCE.rsplit("/", 1)[0])
        assert cli.lookup([])["error"]["code"] == 6
    for flags in (["--json"], []):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[(empty.encode(), "application/rss+xml", cli.SOURCE)]), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--episode", "1", *flags]) == 0
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No episodes listed" in out.getvalue()

    for bad in (XML.replace("<item>", "<entry>").replace("</item>", "</entry>"),
                empty.replace("description", "summary"), empty.replace('rel="self"', 'rel="other"'),
                empty.replace("</rss>", "Service unavailable</rss>"),
                empty.replace("<ttl>60</ttl>", '<ttl>60</ttl><image><link rel="next"/></image>'),
                empty.replace("atom:link", "atom:title"),
                empty.replace("In this", "Under maintenance"),
                empty.replace("</channel>", "Unavailable</channel>"),
                empty.replace("</channel>", "<link rel='next'/></channel>"), empty[:-15]):
        invoke(6, bad)


if __name__ == "__main__":
    check_empty_results()
    raise SystemExit(main())
