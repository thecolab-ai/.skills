#!/usr/bin/env python3
"""Offline ART table and CLI checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=timezone.utc)


def invoke(argv, body="", failure=None, expected=0, final=cli.URL):
    out = io.StringIO()
    with patch.object(cli, "datetime", Clock), redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", final), side_effect=failure):
        code = cli.main(["times", *argv, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_times():
    smoke_test.check_fixture()
    text = smoke_test.SAMPLE.read_text(encoding="utf-8")
    for key in cli.CATEGORIES.values():
        data = invoke(["--category", key], text)
        assert data["meta"]["total"] == 13 and len(data["results"]) == 1
        assert data["meta"]["warnings"] and data["results"][0]["key"] == key
    assert invoke([], text.replace("2026", "2025"))["meta"]["warnings"]
    recent = text.replace("May", "June").replace("31 October", "30 November")
    assert not invoke([], recent)["meta"]["warnings"]
    invoke(["--category", "student"], expected=2)
    for label, key in [("‘Stūdent—Refusal’", "student-refusal"), ("refugee", "protection"),
                       ("Sponsor approval", "nomination"), ("Nomination/Sponsor approval", "nomination"),
                       ("All migration case categories", "migration")]:
        assert invoke(["--category", label], text)["results"][0]["key"] == key
    invoke([], text, final=cli.URL + "?home", expected=6)
    invoke([], "<main>Unavailable</main>" + text, expected=6)
    invoke([], "<main>" + text, expected=6)
    invoke([], expected=6)
    pager = '<nav><a href="?page=1" rel="next">Next</a></nav>'
    report = "<main>" + text + "</main>"
    assert invoke([], pager + report)["meta"]["total"] == 13
    invoke([], '<head><link rel="next" href="?page=2"></head>' + report, expected=6)
    invoke([], '<main>' + text + '<a href="?page=2">2</a></main>', expected=6)
    invoke([], '<main><!--' + text + '--></main>', expected=6)
    invoke([], "<main>" + text + pager + "</main>", expected=6)
    invoke([], text + '<link rel = next href="?page=2">', expected=6)
    invoke([], text + recent, expected=6)
    invoke([], text.replace("31 October 2026", "31 December 9999").replace("1 May 2026", "1 July 9999"), expected=6)
    invoke([], text + text.replace("10 days", "12 days"), expected=6)
    for old, new in (("May", "April"), ("2026", "2027"),
                     ("95%", "90%"),
                     ("</table>", ""),
                     ("<strong>1 year</strong></td>", "<strong>pending</strong></td>"),
                     ("All migration case categories", "Unknown total"),
                     ("1 year</strong> from", "9 months</strong> from")):
        assert old in text
        invoke(["--category", "protection"], text.replace(old, new), expected=6)
    for old, new, key, label in [
            ("10 days", "5 weeks", "bridging", "Bridging"), ("10 days", "", "bridging", "Bridging"),
            ("10 days", "3 years", "bridging", "Bridging"),
            ("4 years and 6 months", "11 months", "protection", "Protection"),
            ("<td>Other</td>", "<td>Other</td><td>extra</td>", "other", "Other"),
            ("<td>Other", "Other", "other", "Other"),
            ("Family", "New type", "family", "New type"),
            ("4 years and 6 months", "pending", "protection", "Protection")]:
        changed = text.replace(old, new)
        result = invoke([], changed * 2)
        assert len(result["results"]) == 12 and result["meta"]["skipped_count"] == 1
        assert label in result["meta"]["skipped"][0] and label in result["meta"]["warnings"][0]
        invoke(["--category", key], changed, expected=6)
    duplicate = text.replace("Family", "Partner")
    assert invoke(["--category", "protection"], duplicate)["meta"]["skipped_count"] == 2
    invoke(["--category", "partner"], duplicate, expected=6)
    invoke([], failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke([], failure=cli.nzfetch.FetchError("unavailable"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke([], failure=limited, expected=4)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_times()
        report["checks"].append("ART coverage, reporting periods, durations and outages")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
