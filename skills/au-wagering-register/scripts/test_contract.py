#!/usr/bin/env python3
"""Offline ACMA register tests."""
from datetime import datetime
import html
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime.fromisoformat("2026-12-23T12:00:00+00:00")


def sample():
    rows = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    body = ('<html><script>{"dateModified": "2026-12-17T12:49:32+11:00"}</script>'
            '<h2>Register of licensed interactive gambling providers</h2><table>')
    for i, row in enumerate(rows):
        tag = "td" if i else "th"
        body += "<tr>" + "".join(f"<{tag}>{html.escape(c)}</{tag}>" for c in row) + "</tr>"
    return body + "</table><p>Last updated: 17 December 2026</p></html>"


def fixtures():
    page = sample()

    def run(*args, source=page, now=NOW, final=cli.URL):
        reply = (source.encode(), "text/html", final) if isinstance(source, str) else source
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as fetch:
            data = cli.run([*args, "--json"], now)
            if fetch.called:
                assert fetch.call_args.args == (cli.URL,)
                assert fetch.call_args.kwargs["allowed_hosts"] == {"www.acma.gov.au"}
            assert data["meta"]["retrieved_at"].endswith("Z")
            return data

    hit = run("--trading-name", "bet you can")
    row, = hit["results"]
    assert row["trading_name"].endswith("(not currently operational)")
    assert row["host"] is None and row["website_text"] == "No current URL"
    assert hit["meta"]["latest_data"] == "2026-12-17T12:49:32+11:00"
    print("[PASS] fixture ACMA qualifier, date and missing website")

    first = run("--host", "WWW.Tab.com.au", "--limit", "1")
    second = run("--host", "www.tab.com.au", "--offset", "1")
    assert first["meta"]["total"] == 2 and first["meta"]["next_offset"] == 1
    assert first["results"][0]["licence_holder"] == "UBET NT Pty Ltd"
    assert second["meta"]["paging_finished"] and second["meta"]["next_offset"] is None
    assert second["results"][0]["licensing_authority"] == "Queensland Office of Liquor & Gaming Regulation"
    assert run("--holder", "ubet")["results"] == first["results"] + second["results"]
    assert run("--trading-name", "Tāb–QLD")["results"] == second["results"]
    assert run("--holder", "U Bet NT")["results"] == first["results"]
    dotted = page.replace("Bet You Can", "Example.com.au")
    assert run("--trading-name", "Examplecomau", source=dotted)["results"][0]["host"] is None
    authority_host = "example.gov.au"
    link = f"https://{authority_host}/licensing"
    linked = page.replace("NT Director-General", f'<a href="{link}">NT Director-General</a>')
    hit = run("--authority", "director–general", source=linked)
    assert hit["meta"]["total"] == 1 and hit["results"][0]["authority_url"] == link
    unsafe = linked.replace(authority_host, authority_host + ".invalid")
    assert run("--authority", "director", source=unsafe)["results"][0]["authority_url"] is None
    ambiguous = linked.replace("</a>", "</a><a href='/other'>Other</a>")
    assert run("--authority", "director", source=ambiguous)["results"][0]["authority_url"] is None
    assert run("--authority", " ’ ")["error"]["code"] == 2
    assert run("--authority", "director", "--host", "www.tab.com.au")["error"]["code"] == 2
    print("[PASS] fixture shared host, holder and paging")

    for args in ((), ("--trading-name", " "), ("--holder", "missing"), ("--host", "tab.com.au"),
                 ("--host", "www.tab.com.au.example"), ("--host", "www.tab.com.au/path"),
                 ("--host", "test@www.tab.com.au"), ("--holder", "ubet", "--offset", "2"),
                 ("--holder", "ubet", "--limit", "0")):
        assert run(*args)["error"]["code"] == 2
    print("[PASS] fixture unknown, lookalikes, invalid inputs and offset")

    unrelated = page.replace("Register of licensed interactive gambling providers", "Archived table")
    assert run("--holder", "ubet", source=unrelated)["error"]["code"] == 6
    paged = page.replace("</html>", "<link REL = 'alternate NeXt'></html>")
    assert run("--holder", "ubet", source=paged)["error"]["code"] == 6
    malformed = page.replace("www.tab.com.au", "[bad", 1)
    partial = run("--holder", "ubet", source=malformed)
    assert partial["results"] == second["results"] and partial["meta"]["skipped_count"] == 1
    assert "TAB (NT)" in partial["meta"]["skipped"][0]
    assert run("--holder", "ubet", "--offset", "1", source=malformed)["error"]["code"] == 6
    for bad in (page.replace("UBET NT", "UBET &#65533;"), page.replace("UBET NT", "UBET �"),
                page.replace("TAB (NT)", "<strike>TAB (NT)</strike>"),
                page.replace("<tr><td>TAB (NT)", '<tr style="visibility:hidden"><td>TAB (NT)'),
                page.replace("<tr><td>TAB (NT)", '<tr aria-hidden="true"><td>TAB (NT)'),
                page.replace("<tr><td>TAB (NT)", "<tr hidden><td>TAB (NT)"),
                page.replace("<td>TAB (NT)", '<td colspan="2">TAB (NT)')):
        partial = run("--host", "www.tab.com.au", source=bad)
        assert partial["results"] == second["results"] and partial["meta"]["skipped_count"] == 1
        assert "TAB (NT)" in partial["meta"]["warning"]
        assert run("--trading-name", "TAB NT", source=bad)["error"]["code"] == 6
    assert run("--holder", "ubet", source=page.replace("<td>", '<td rowspan="2">', 1))["error"]["code"] == 6
    assert run("--holder", "UBET NT", source=malformed)["error"]["code"] == 6
    for old, new in (("Licence holder", "Other"), ("<td>TAB (NT)", "<td>"), ("</tr>", ""),
                     ("</html>", ""), ("17 December", "15 December"), ("www.tab.com.au", "x@y.test"),
                     ("</table>", '</table><a rel="next">')):
        assert old in page
        result = run("--holder", "ubet", source=page.replace(old, new, 1))
        if old in ("<td>TAB (NT)", "www.tab.com.au"):
            assert result["meta"]["skipped_count"] == 1 and len(result["results"]) == 1
        else:
            assert result["error"]["code"] == 6
    assert run("--holder", "ubet", now=NOW.replace(year=2025))["error"]["code"] == 6
    for offset in ("+10:60", "+11:00:30"):
        assert run("--holder", "ubet", source=page.replace("+11:00", offset))["error"]["code"] == 6
    assert "93 days" in run("--holder", "ubet", now=NOW.replace(year=2027))["meta"]["warning"]
    assert run("--holder", "ubet", source="")["error"]["code"] == 6
    print("[PASS] fixture stale, future, mismatched dates, changed table, paging and truncation")

    for problem, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                          (cli.nzfetch.RateLimited("HTTP 429", retry_after="40"), 4)):
        failure = run("--holder", "ubet", source=problem)
        assert not failure["results"] and failure["error"]["code"] == code
    assert failure["error"]["retry_after"] == "40"
    print("[PASS] fixture blocked, timeout and 429")

    header = page.split("</tr>")[0] + "</tr></table>" + page.split("</table>")[1]
    for broken in (header, header.replace("</table>", "Unavailable</table>"), page.replace("<td>", "<td></td>", 1)):
        assert run("--holder", "Missing", source=broken)["error"]["code"] == 6
    assert run("--holder", "ubet", final=cli.URL + "/")["results"] == first["results"] + second["results"]
    assert run("--holder", "ubet", final=cli.URL + "/archive")["error"]["code"] == 6


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        sys.exit(1)
    fixtures()
