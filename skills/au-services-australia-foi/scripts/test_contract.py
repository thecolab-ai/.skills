#!/usr/bin/env python3
"""Offline log, provenance and error checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=tz)


def invoke(argv, body="", failure=None, expected=0):
    out = io.StringIO()
    with patch.object(cli, "datetime", Clock), redirect_stdout(out), patch.object(
            cli, "fetch", return_value=body, side_effect=failure):
        code = cli.main([*argv, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_log():
    smoke_test.check_fixture()
    text = smoke_test.SAMPLE.read_text(encoding="utf-8")
    empty = text.split("<tbody>")[0] + "<tbody></tbody>" + text.split("</tbody>")[1]
    data = invoke(["--lex", "92581"], empty)
    assert data["results"] == [] and "No current disclosures listed" in data["meta"]["warnings"][0]
    with patch.object(cli, "fetch", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "No current disclosures listed" in out.getvalue() and cli.INDEX in out.getvalue()
    invoke(["--offset", "1"], empty, expected=2)
    invoke([], empty.replace("<table", "Unable to load log<table"), expected=6)
    invoke([], empty.replace("</html>", "<link rel='next' href='?page=2'></html>"), expected=6)
    invoke([], text.replace("<tr>", "<row>"), expected=6)
    invoke([], empty.replace("</tbody>", "Unavailable</tbody>"), expected=6)
    invoke(["absent"], "<html>Unavailable<!--" + text + "--></html>", expected=6)
    invoke(["absent"], text.replace("<html>", "<html>\ufffd"), expected=6)
    for term in ("upon request.", "Sections of the Act:"):
        assert invoke([term], text)["results"]
    changed = text.replace("myGov", "Café’s – “Forms”")
    assert invoke(["Cafe's - \"Forms\""], changed)["results"]
    for query in ("LEX92581", "LEX 92581", "“lex–92581”"):
        for args in ([query], ["--lex", query]):
            row, = invoke(args, text)["results"]
            assert row["lex_mentions"] == ["92581"] and row["access"] == "request"
    assert invoke(["--lex", "92054"], text.replace("LEX 92054", "LEX–92054"))["meta"]["matched"] == 1
    possessive = text.replace("LEX 92054:", "LEX 92054’s release:")
    assert invoke(["--lex", "92054"], possessive)["results"][0]["lex_mentions"] == ["93734", "92054"]
    for invalid in ("−92581", "92581-", "92’581", "LEX 92'581", "LEX --92581"):
        invoke(["--lex", invalid], text, expected=2)
    for broken in (text.replace("Taxable", "Tax\ufffdable"),
                   text.replace("<tr><td>", "<tr hidden><td>", 1)):
        out = invoke([], broken)
        assert out["meta"]["skipped"] == [1] and out["meta"]["skipped_count"] == 1
        assert len(out["results"]) == 2 and not out["meta"]["paging_complete"]
        assert "[1]" in invoke(["Payment Summary"], broken, expected=6)["error"]["message"]
    invoke([], text + '<a href="?page=2" REL = "nofollow next">More</a>', expected=6)
    args = []
    partial = text.replace("15 December 2026", "")
    result = invoke(["--lex", "92054"], partial)
    assert result["meta"]["skipped"] == [1] and not result["meta"]["paging_complete"]
    assert result["results"][0]["published"] == "2026-09-10"
    missing = invoke(["--lex", "95146"], partial, expected=6)
    assert not missing["results"] and missing["meta"]["skipped"] == [1]
    for changed in (text.replace("17 December", "10 December"), text.replace("/sites/", "//elsewhere/"),
                    text.replace("#contactus", "#broken"), text.replace("LEX 92581", "Unknown")):
        assert invoke([], changed)["meta"]["skipped"]
    result = invoke(["--limit", "1", "--offset", "1"], text)
    assert result["meta"]["total"] == 3 and result["meta"]["next_offset"] == 2
    assert result["results"][0]["lex_mentions"] == ["92581"]
    assert result["meta"]["latest_data"] == "2026-12-17"
    assert result["meta"]["latest_publication"] == "2026-12-15"
    assert invoke(["myGov", "--lex", "92054"], text)["results"][0]["published"] == "2026-09-10"
    assert invoke(["--access", "request"], text)["meta"]["matched"] == 1
    assert invoke(["--offset", "4"], text)["meta"]["warnings"]
    invoke(["--offset", "4"], partial, expected=6)
    miss = invoke(["unmatched"], text)
    assert miss["results"] == [] and miss["meta"]["matched"] == 0 and miss["meta"]["warnings"]
    assert invoke(args, text.replace("2026", "2020"))["meta"]["warnings"]
    for bad in (["--access", "other"], ["--lex", "9205"], ["--lex", " "], ["--lex", "-92581"],
                ["--lex", "LEX 92581 and 92054"], [" "],
                ["--limit", "0"], ["--offset", "-1"], ["--limit", "101"]):
        invoke(bad, text, expected=2)
    for malformed in ("", text[:-12], text.replace("Published date", "Date"),
                      text.replace("<tr>", "<tr new>"),
                      text.replace("2026", "2999"), text.replace("<td>", "<td><td>"),
                      text.replace("Exemptions", "Unknown"),
                      text.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke(args, malformed, expected=6)
    invoke(args, failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke(args, failure=cli.nzfetch.FetchError("unavailable"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(args, failure=limited, expected=4)["error"]["retry_after"] == "45"


def check_redirects():
    url = cli.INDEX
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "", url + "?context=64107")):
        assert cli.fetch(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "", url + "?context=43916")):
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch(url)


if __name__ == "__main__":
    check_redirects()
    import cli
    assert cli.search_key("Hawke’s Bāy–2026") == cli.search_key("Hawkes Bay 2026")
    assert cli.search_key(" \u200b’ ") == ""

    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_log()
        report["checks"].append("Disclosure rows, LEX mentions and access, offsets, stale dates and outages")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
