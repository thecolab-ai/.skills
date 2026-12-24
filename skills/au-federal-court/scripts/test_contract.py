#!/usr/bin/env python3
"""Offline RSS and CLI checks."""
import io
from datetime import datetime, timezone
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill



def invoke(argv, body="", failure=None, expected=0):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_text", return_value=body, side_effect=failure):
        code = cli.main([*argv, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_index():
    smoke_test.check_fixture()
    sample = smoke_test.SAMPLE.read_text(encoding="utf-8")
    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            return cls(2026, 12, 24, tzinfo=timezone.utc)

    with patch.object(cli, "datetime", Clock):
        import re
        empty_feed = re.sub(r"<item>.*?</item>", "", sample, flags=re.S)
        empty = invoke([], empty_feed)
        assert empty["results"] == [] and "No judgments listed" in empty["meta"]["note"]
        from contract_test import assert_empty_text
        with patch.object(cli.nzfetch, "fetch_text", return_value=empty_feed):
            assert_empty_text(cli.main, [], "No judgments listed")
        invoke([], sample.replace("<item>", "<entry>").replace("</item>", "</entry>"), expected=6)
        assert "14 days" in invoke(["--search", "Sübject"], sample.replace("Dec", "Jan"))["meta"]["note"]
        latest = invoke(["--limit", "1"], sample)
        assert latest["meta"]["next_offset"] == 1 and not latest["meta"]["paging_complete"]
        assert latest["results"][0]["citation"] == "[2026] FCA 2058"
        assert invoke(["--offset", "1"], sample)["results"][0]["court"] == "FCAFC"
        assert invoke(["--citation", "[2026] fcafc 169"], sample)["meta"]["matched"] == 1
        found = invoke(["--search", "SUBJECT"], sample)
        assert "Partial" in found["meta"]["note"] and found["results"][0]["matched_in"] == ["description"]
        assert "description" not in found["results"][0]
        assert "No matching" in invoke(["--search", "absent"], sample)["meta"]["note"]
        assert invoke(["--court", "fca"], sample)["meta"]["in_scope"] == 1
        for args in (["--offset", "2"], ["--court", "HCA"], ["--search", " "],
                     ["--limit", "0"], ["--citation", "[2026] FCA 9999"]):
            invoke(args, sample, expected=2)
        link = "<link>https://www.judgments.fedcourt.gov.au/rss/judgments-list</link>"
        about = "<description>Lastest Judgments from the Federal Court</description>"
        for shell in (sample, empty_feed):
            for old, new in ((link, ""), (about, ""), (about, "<description/>"), (' version="2.0"', ""),
                             (link, "<link>https://example.org/feed</link>"), (about, about + "Service unavailable")):
                assert old in shell
                invoke([], shell.replace(old, new, 1), expected=6)
        invoke([], empty_feed.replace("Lastest Judgments", "Unable to load judgments"), expected=6)
        for old, new in (("2026fcafc0169", "2026fcafc0170"), ("pubDate", "issued"),
                         ("+1100", ""), ("23 Dec", "30 Dec"),
                         ("</rss>", ""), ("<channel>", '<channel><link rel="next"/>'),
                         ("Judgments RSS", "News")):
            invoke([], sample.replace(old, new), expected=6)
        for bad in ("", "<!DOCTYPE rss>" + sample, sample.replace("</channel>", sample.split("<item>")[0]),
                    "<rss><channel><title>Judgments RSS</title></channel></rss>"):
            invoke([], bad, expected=6)
        duplicate = sample.replace("</channel>", "<item>" + sample.split("<item>")[-1].split("</channel>")[0] + "</channel>")
        invoke([], duplicate, expected=6)
    invoke([], failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke([], failure=cli.nzfetch.FetchError("unavailable"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke([], failure=limited, expected=4)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_index()
        report["checks"].append("Court RSS publication times, matching, pagination and errors")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
