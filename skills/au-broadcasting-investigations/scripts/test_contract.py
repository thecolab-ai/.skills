#!/usr/bin/env python3
"""Offline tests for ACMA CSV and listing boundaries."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import Mock, patch

import cli
from smoke_test import SAMPLE, fixture, payload
from contract_test import audit_skill


def boundary(n, rows):
    items = ''.join(f'<div class="expandable-record"><div><label>Report published</label>{r[-1]}</div></div>'
                    for r in rows)
    last = '<a href="?page=1" title="Go to last page">' if not n else ''
    return (f'<a href="?page={n}" title="Current page"></a>{items}{last}'
            '<a href="/data/investigations-tv-broadcasting/csv"></a></html>')


START = boundary(0, SAMPLE[1:3])
END = boundary(1, SAMPLE[3:])


def run(code=0, search=None, data=None, start=START, end=END, args=None):
    out = io.StringIO()
    argv = args or ["tv", "2026"]
    if search is not None:
        argv += ["--search", search]
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), patch.object(
            cli, "fetch", side_effect=[start, end, data if data is not None else payload(SAMPLE)]):
        clock.now.return_value = datetime(2026, 12, 23)
        assert cli.main([*argv, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["retrieved_at"] and doc["meta"]["source_url"]
    if code:
        assert not doc["results"] and doc["error"]["code"] == code
    return doc


def checks():
    fixture()
    listing = cli.BASE + "/investigations-tv-broadcasters"
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            (START.encode(), "text/html", listing), (END.encode(), "text/html", listing)]):
        assert cli.lookup(["tv", "2026"])["error"]["code"] == 6
    assert run(search="bi-772")["meta"]["returned"] == 1
    assert run(search="“BI772”")["results"][0]["report_references"] == ["BI-772"]
    # An ampersand must not match the middle of "Standard" or "Brandon".
    literal = deepcopy(SAMPLE)
    literal[1][0] = "Q&A"
    literal[3][0] = "Brandon"
    assert [r["program_or_subject"] for r in run(search="&", data=payload(literal))["results"]] == [
        "Q&A", "Freya Fires Up", "Hard Quiz"]
    assert run(search="Q&", data=payload(literal))["results"][0]["program_or_subject"] == "Q&A"
    literal[2][0] = "BI-999"
    assert run(search="BI-999", data=payload(literal))["results"][0]["program_or_subject"] == "BI-999"
    rows = deepcopy(SAMPLE)
    rows[1][0] = "Example & Co"
    rows[1][3] = "Breach (ref. ACMA report)"
    first = START.replace('<label>Report published</label>',
                          '<label>Program or subject</label>Example &amp; Co</div><div>'
                          f'<label>Station or licensee</label>{rows[1][1]}</div><div>'
                          '<label>Report published</label>', 1)
    first = first.replace("15/12/2026</div>", '15/12/2026</div>'
                          '<a class="file-title" href="/example.pdf">BI-716 and BI-717 Report<span>PDF</span></a>')
    for term in ("BI–716", "bi717", "“Exāmple and Co”"):
        row, = run(search=term, start=first, data=payload(rows))["results"]
        assert row["linked_titles"] == ["BI-716 and BI-717 Report"]
        assert row["report_references"] == ["BI-716", "BI-717"]
        assert row["titles_source_url"] == listing
    no_ref = first.replace("BI-716 and BI-717 Report", "Report")
    assert run(start=no_ref, data=payload(rows))["results"][0]["report_references"] == []
    unrelated = '<a class="file-title" href="/other.pdf">BI-888 Report</a>'
    outside = first.replace('</a></div>', '</a></div>' + unrelated, 1)
    run(2, "BI888", start=outside, data=payload(rows))
    # The needed card can fall between the two pages checked for coverage.
    with patch.object(cli, "fetch", side_effect=[START.replace("page=1", "page=2"),
                                               END.replace("page=1", "page=2"),
                                               first.replace("page=0", "page=1")]) as fetch:
        bounds, titles = cli.coverage(listing, "/data/investigations-tv-broadcasting/csv")
        assert bounds[0] == 6 and titles(2, rows[1]) == (listing + "?page=1", ["BI-716 and BI-717 Report"])
        fetch.assert_called_with(listing + "?page=1")
    # Missing optional file titles cannot erase verified CSV findings.
    for bad in (first.replace("file-title", "unknown"), first.replace("Example", "Another"),
                first.replace("</span></a>", "</span>"), first.replace("Report<span>", "Report�<span>")):
        doc = run(start=bad, data=payload(rows))
        partial = doc["meta"]
        assert partial["partial"] and partial["returned"] == 4 and partial["skipped_count"] == 0
        assert "Example & Co" in partial["reference_warnings"][0]
        assert doc["results"][0]["findings"] == rows[1][3]
        assert run(search="Example", start=bad, data=payload(rows))["meta"]["returned"] == 1
        run(6, "BI-716", start=bad, data=payload(rows))
    bounds = (4, [r[-1] for r in rows[1:]], [])
    for code, error in [(5, cli.nzfetch.FetchError("timeout")), (4, cli.nzfetch.Blocked("403"))]:
        unavailable = Mock(side_effect=error)
        with patch.object(cli, "coverage", return_value=(bounds, unavailable)), patch.object(
                cli, "fetch", return_value=payload(rows)):
            doc = cli.lookup(["tv", "2026", "--search", "Example"])
            assert doc["meta"]["partial"] and doc["results"][0]["findings"] == rows[1][3]
            assert cli.lookup(["tv", "2026", "--search", "BI716"])["error"]["code"] == code
    assert run(search="NO   breach")["meta"]["returned"] == 2
    for args in (["tv", "26"], ["tv", "2027"], ["web", "2026"], ["tv", "2026", "--search", " "]):
        run(2, args=args)
    run(2, "absent title")
    run(2, args=["tv", "2017"])
    for bad in (payload(SAMPLE[:-1]), payload(SAMPLE).replace("issue,", "other,"), "", '"broken'):
        run(6, data=bad)
    for end in (START, END[:-7], END.replace("27/11", "21/11"), END.replace("page=1", "page=2")):
        run(6, end=end)
    for i, value in [(0, ""), (1, "�"), (3, ""), (4, "https://example.org/"), (5, "TBC"), (5, "15/12/2027")]:
        rows = deepcopy(SAMPLE)
        rows[1][i] = value
        m = run(data=payload(rows))["meta"]
        assert m["partial"] and m["returned"] == 3 and m["skipped_count"] == 1
        assert "Tipping Point Australia" in m["skipped"][0] or "Eastern Australia" in m["skipped"][0]
        run(6, "BI-772", data=payload(rows))
    rows = deepcopy(SAMPLE)
    rows[2][4] = ""
    assert run(data=payload(rows))["results"][1]["linked_content"] is None
    rows[2] = rows[3]
    assert run(data=payload(rows))["meta"]["skipped_count"] == 2
    run(4, start=cli.nzfetch.Blocked("403"))
    run(5, end=cli.nzfetch.FetchError("timeout"))
    assert run(4, data=cli.nzfetch.RateLimited("429", retry_after="9"))["error"]["retry_after"] == "9"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
