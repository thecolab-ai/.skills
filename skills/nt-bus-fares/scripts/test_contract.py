#!/usr/bin/env python3
"""Offline fare dates, amount, damaged rows and error handling."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture, PAGE


def invoke(code=0, source=PAGE, args=(), error=None):
    out = io.StringIO()
    with patch.object(cli, "fetch_page", return_value=source, side_effect=error), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    fixture()
    meta = invoke()["meta"]
    assert meta["latest_data"] == "2026-12-10"
    notes = meta["conditions"]
    for old, new in (("after 3 hours", "after 1.3 hours"), ("after 3 hours", "after 3 hours or 4-hours")):
        changed = invoke(source=PAGE.replace(old, new))["meta"]
        assert changed["partial"] and "missed_tap" not in changed["conditions"]
    hidden = PAGE.replace("<ul>", "<div hidden><ul>", 1).replace("</ul>", "</ul></div>", 1)
    hidden_doc = invoke(source=hidden)
    assert hidden_doc["meta"]["partial"] and all(r["category"] != "free" for r in hidden_doc["results"])
    assert "same device" in notes["tap"] and "No extra fee" not in notes["tap"]
    assert "No extra fee" in notes["missed_tap"] and "exception for free travel" in notes["compliance"]
    for old, new, missing in (("after 3 hours", "after 4 hours", "missed_tap"),
                              ("same device", "<del>same device</del>", "tap"),
                              ("Compliance", "Other", "compliance"),
                              ("If you forget to tap off", "Other", "missed_tap")):
        result = invoke(source=PAGE.replace(old, new))
        m = result["meta"]
        assert missing not in m["conditions"] and m["partial"] and m["skipped_count"] == 1
        assert m["returned"] == 4 and m["conditions"]["group"] == notes["group"]
    repeated = PAGE.replace("school students", "“Ān–adult”")
    broken = invoke(source=PAGE.replace("school students</li>", "school students"))
    assert broken["meta"]["skipped"] == ["free entry 1"] and broken["meta"]["returned"] == 3
    assert broken["results"][0]["description"] == "children under 5"
    m = invoke(source=repeated)["meta"]
    assert m["skipped_count"] == 2 and m["returned"] == 2
    with patch.object(cli, "fetch_page", return_value=repeated), redirect_stdout(io.StringIO()) as buff:
        assert cli.main([]) == 0
    assert all(text in buff.getvalue() for text in ("days old", "Skipped | 2", "No extra fee", "same device",
                                                   "exception for free travel"))
    invoke(2, args=["--unknown"])
    for bad in ("", PAGE[:-10], PAGE.replace("</html>", '<a rel="nofollow NEXT" href="?page=2">More</a></html>'),
                PAGE.replace("Monday", "Tuesday"), PAGE.replace("24 January", "23 January"),
                PAGE.replace("2026-", "2099-"), PAGE.replace("New fare", "Withdrawn"),
                PAGE.replace("$1 for", "<s>$1</s> for", 1), PAGE.replace("</html>", '<a rel="next"></html>')):
        invoke(6, bad)
    for old, new, kept in (("Who pays $1", "Who pays $2", 3), ("free for", "paying", 2),
                           ("school students", "�", 3), ("school students", "an adult", 2),
                           ("<li>", '<li style="display : none">', 3), ("Group travel", "Other", 4),
                           ("3 hours:", "2 hours:", 3)):
        m = invoke(source=PAGE.replace(old, new, 1))["meta"]
        assert m["partial"] and m["total"] is None and m["returned"] == kept and m["skipped"]
    invoke(4, error=cli.nzfetch.Blocked("challenge"))
    assert invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="8"))["error"]["retry_after"] == "8"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url + "/")):
        assert cli.fetch_page(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url.rsplit("/", 1)[0])):
        with TestCase().assertRaises(ValueError):
            cli.fetch_page(url)


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
