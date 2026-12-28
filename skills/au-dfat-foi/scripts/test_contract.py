#!/usr/bin/env python3
"""Offline log, provenance and error checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=tz)


def invoke(argv, body="", failure=None, expected=0, final=None):
    if final is None:
        final = cli.INDEX + ("-" + argv[argv.index("--archive") + 1] if "--archive" in argv else "")
    out = io.StringIO()
    with patch.object(cli, "datetime", Clock), redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", final), side_effect=failure):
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
    args = []
    withdrawn = text.replace('<div class="views-row">', '<!--<div class="views-row">', 1)
    invoke([], withdrawn.replace("<h2>Older disclosure logs", "-->Unavailable<h2>Older disclosure logs"), expected=6)
    result = invoke(["--limit", "1", "--offset", "1"], text)
    assert result["meta"]["total"] == 3 and result["meta"]["next_offset"] == 2
    assert result["results"][0]["reference"] == "LEX13895"
    assert result["meta"]["latest_data"] == "2026-12-16"
    assert invoke(["CONTRACT"], text)["meta"]["matched"] == 2
    invoke(["--offset", "3"], text, expected=2)
    invoke(["zzzzqxvnomatch", "--offset", "1"], text, expected=2)
    miss = invoke(["zzzzqxvnomatch"], text, final=cli.INDEX + "/")
    assert not miss["results"] and miss["meta"]["matched"] == 0 and miss["meta"]["total"] == 3
    invoke(["zzzzqxvnomatch"], text, final=cli.ROOT, expected=6)
    assert invoke(args, text.replace("2026", "2020"))["meta"]["warnings"]
    groups = text.replace("number: LEX14370", "number: LEX14370; 14371")
    assert invoke(["--number", "14371"], groups)["results"][0]["reference"].endswith("14371")
    assert invoke(["--number", "lex–14371"], groups)["results"][0]["reference"].endswith("14371")
    invoke(["--number", "CON14371"], groups, expected=2)
    joined = groups.replace("; 14371", " / 14371 and CON002")
    for number in ("14371", "LEX14371", "002", "CON002"):
        assert invoke(["--number", number], joined)["meta"]["matched"] == 1
    invoke(["--number", "LEX002"], joined, expected=2)
    invoke(["--number", "-14370"], text, expected=2)
    assert invoke(["--number", "CON 002"], text.replace("LEX14370", "CON002"))["meta"]["matched"] == 1
    assert invoke(["--number", "LEX14370"], text)["results"][0]["entry_url"] == (
        cli.INDEX + "#foi-ref-155549-lex14370")
    ambiguous = text.replace("foi-ref-155416-lex13895", "foi-ref-155549-lex14370")
    assert "entry_url" not in invoke(["--number", "14370"], ambiguous)["results"][0]
    mixed_quotes = text.replace("<html>", "<html><div id='foi-ref-155549-lex14370'></div>")
    assert "entry_url" not in invoke(["--number", "14370"], mixed_quotes)["results"][0]
    for damaged in (text.replace("16 December", "32 December"), text.replace("16 December 2026", "16 December 2999"),
                    text.replace("FOI request", "Unknown", 1), text.replace("</a>", "", 1)):
        data = invoke([], damaged)
        assert [r["reference"] for r in data["results"]] == ["LEX13895", "LEX14114"]
        assert data["meta"]["skipped"] == 1 and data["meta"]["total"] == 3
        assert data["meta"]["skipped_entries"] == ["entry 1 (LEX14370)"]
        invoke(["CN3562519"], damaged, expected=6)
        invoke(["--number", "14370"], damaged, expected=6)
    repeated = text.replace("number: LEX14370", "number: LEX13895")
    rows = invoke(["--number", "13895"], repeated)["results"]
    assert len(rows) == 2 and all(r["warnings"] for r in rows)
    partial = smoke_test.SAMPLE.with_name("2023.html").read_text(encoding="utf-8")
    assert invoke(["--archive", "2023"], partial)["results"][0]["request"] is None
    invoke(["--archive", "2023", "any"], partial, expected=6)
    mixed = partial.replace("</sup></h4><h4>Information", "</sup></h4><p>Any contract</p><h4>Information", 1)
    assert invoke(["--archive", "2023", "contract"], mixed)["meta"]["missing_request_text"] == 1
    assert invoke(["--archive", "2023", "contract"], mixed)["meta"]["missing_request_references"]
    invoke(["--archive", "2023", "contract", "--offset", "1"], mixed, expected=6)
    assert invoke(["--archive", "2023"], partial.replace("lex9240.pdf", "lex%209240.pdf"))[
        "results"][0]["access"] == "pdf"
    contact = partial.replace('<a href="/sites/default/files/dfat-foi-lex9240.pdf"',
                              'If you wish to obtain copies <a href="mailto:foi@dfat.gov.au"')
    assert invoke(["--archive", "2023"], contact)["results"][0]["access"] == "request"
    for bad in (["--archive", "2022"], ["--number", "1437"], ["--number", " "], [" "],
                ["--limit", "0"], ["--offset", "-1"], ["--limit", "101"]):
        invoke(bad, text, expected=2)
    invoke(["--archive", "2024"], partial, expected=6)
    for malformed in ("", text[:-12], text.replace("Date of access", "Date"),
                      text.replace("2026", "2999"),
                      text.replace("FOI Reference number", "No.", 1), text.replace("</a>", ""),
                      text.replace("Older disclosure logs", "End"), text.replace("views-row", "other"),
                      text.replace("</html>", '<a REL = next href="?page=2">More</a></html>'),
                      text.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke(args, malformed, expected=6)
    invoke(args, failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke(args, failure=cli.nzfetch.FetchError("unavailable"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(args, failure=limited, expected=4)["error"]["retry_after"] == "45"


def check_empty():
    text = smoke_test.SAMPLE.read_text()
    empty = text.split('<div class="views-row">')[0] + text[text.index("<h2>Older disclosure logs"):]
    invoke([], empty, expected=6)
    invoke([], empty.replace("</h1>", '</h1><div class="view-content"></div></div>'), expected=6)
    invoke([], empty.replace("</h1>", "</h1>Unable to load"), expected=6)


if __name__ == "__main__":
    check_empty()
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_log()
        report["checks"].append("Disclosure rows, references and archives, offsets, stale dates and outages")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
