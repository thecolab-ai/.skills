#!/usr/bin/env python3
"""Offline schedule and announcement integrity checks."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture


def cases():
    page = check_fixture()
    with patch.object(cli, "fetch", return_value=page) as fetch:
        for args in (["--day", "today"], [" "]):
            assert cli.request(args)["error"]["code"] == 2
        fetch.assert_not_called()
        for args in (["unknown"], ["--day", "Friday"]):
            assert cli.request(args)["error"]["code"] == 2
        fetch.return_value = "<html><ul " + page.split("<ul ", 1)[1]
        assert cli.request([])["meta"]["announcement"] is None
        for old, new in (("TUESDAYS", "WEEKDAYS"), ("8:30AM", "8:65AM"),
                         ("Fitzroy</h2>", "Other</h2>"), ("</li>", ""),
                         ("announcement-bar-text-inner-id", "changed"), ("</html>", ""),
                         ("</ul>", '</ul><a rel="next">'), ("</ul>", '</ul><a href="?page=2">Next</a>')):
            fetch.return_value = page.replace(old, new)
            result = cli.request([])
            assert result["error"]["code"] == 6 and not result["results"], old
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        assert cli.request([])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request([])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request([])["error"]["code"] == 5


def check_empty():
    page = check_fixture()
    empty = page.split("<li>")[0] + "</ul></html>"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL + "/")):
        assert cli.request([])["results"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL.rsplit("/", 1)[0])):
        assert cli.request([])["error"]["code"] == 6
    with patch.object(cli, "fetch", return_value=page + '<link rel="nofollow next" href="/part2">'):
        assert cli.request([])["error"]["code"] == 6
    with patch.object(cli, "fetch", return_value=empty):
        data = cli.request([])
        assert data["results"] == [] and "None listed" in data["meta"]["note"]
        assert data["meta"]["announcement"]
        assert cli.request(["Fitzroy"])["error"]["code"] == 6
    conflict = empty.replace("<ul ", '<ul data-current-context="{&quot;userItems&quot;:[1]}" ')
    for bad in (conflict, "", page.replace("list-item-content", "other"), empty.replace("</ul>", "Unavailable</ul>"),
                empty.replace("</ul>", "</ul><a rel='next'>Next</a>")):
        with patch.object(cli, "fetch", return_value=bad):
            assert cli.request([])["error"]["code"] == 6


def check_cards():
    page = check_fixture().replace("Fitzroy</h2>", "Fītz’roy</h2>")
    schedule = "<p>Our markets operate every week, rain or shine. </p>"
    with patch.object(cli, "fetch", return_value=page.replace("<ul ", schedule + "<ul ")) as fetch:
        meta = cli.request([])["meta"]
        assert meta["regular_schedule"].endswith("rain or shine.") and "closed" in meta["announcement"]
        fetch.return_value = page + schedule
        assert cli.request([])["meta"]["regular_schedule"] is None
    bad = page[page.index("<li>"):page.index("</ul>")].replace("Fītz’roy", "Sample Park")
    mixed = page.replace("</ul>", bad.replace("8:30AM", "unknown") + "</ul>")
    with patch.object(cli, "fetch", return_value=mixed) as fetch:
        for day in ("tue", "Tuesdays", "TUE."):
            data = cli.request(["Brunswick–Street", "--day", day])
            assert [r["suburb"] for r in data["results"]] == ["Fītz’roy"]
            m = data["meta"]
            assert m["partial"] and m["skipped"] == ["Sample Park"]
            assert m["total"] == 2 and m["returned"] == m["skipped_count"] == 1
        assert cli.request(["Sample Park"])["error"]["code"] == 6
        # A stray card outside the list must not turn a partial schedule into a definitive miss.
        fetch.return_value = page.replace("</ul>", "</ul>" + bad)
        assert cli.request(["Sample Park"])["error"]["code"] == 6
        fetch.return_value = page.replace("<ul ", '<ul data-current-context="{&quot;userItems&quot;:[]}" ')
        assert cli.request([])["error"]["code"] == 6
        fetch.return_value = fetch.return_value.replace("[]", "[{&quot;title&quot;:&quot;Other&quot;}]")
        assert cli.request([])["error"]["code"] == 6


if __name__ == "__main__":
    check_cards()
    check_empty()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("announcements_venues_and_errors")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
