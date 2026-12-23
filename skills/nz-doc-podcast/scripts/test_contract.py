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
    data = invoke(0, XML, "--episode", "1")
    row, = data["results"]
    assert row["published"] == "2019-01-23T15:47:00+13:00"
    assert row["duration_hms"] == "0:22:48" and row["audio_url"].endswith(".mp3")
    assert row["transcripts"] == []
    result = invoke(0, XML.replace("Whale", "Kākāpō"), "--query", "kakapo")
    assert result["results"][0]["matched_fields"] == ["description"]


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    bonus = """<item><title>Trailer</title><description>Preview</description>
        <pubDate>Wed, 19 Dec 2018 04:00:00 +0000</pubDate><itunes:duration>0:00:45</itunes:duration>
        <enclosure url="https://media.blubrry.com/example.mp3" type="audio/mpeg"/></item>"""
    data = invoke(0, XML.replace("</channel>", bonus + "</channel>"))
    assert data["meta"]["feed_total"] == 2 and data["results"][1]["episode"] is None
    invoke(2, XML, "--query", "no-match")
    invoke(2, XML, "--episode", "2")
    invoke(2, XML, "--query", "   ")
    invoke(6, "")
    for old, new in (("</rss>", ""), ("2019", "2099"), ("duration", "seconds"),
                     ("0:22:48", "0:62:48"), (">1</podcast", ">2</podcast"),
                     ("media.blubrry.com", "example.invalid"), ("<item>", '<link rel="next"/><item>'),
                     ("<pubDate>Wed, 23", "<pubDate>Wed, 24")):
        invoke(6, XML.replace(old, new))
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] RSS duration, NZ dates, trailer, search, missing entries and blocked source")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
