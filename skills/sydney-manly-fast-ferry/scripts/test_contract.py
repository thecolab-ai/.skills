#!/usr/bin/env python3
"""Offline Manly ferry timetable and failure checks."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixture
from contract_test import audit_skill


def probe(expected, page, mode="manly weekday", failure=None):
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        code = cli.main([*mode.split(), "--json"])
    result = json.loads(out.getvalue())
    assert code == expected, result
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    page = fixture()
    found = probe(0, page)
    assert found["meta"]["period_conflict"] and found["meta"]["total"] == 2
    wharf = probe(0, page, "circular-quay weekend")
    assert wharf["results"][0]["departures"][0] == "07:14"
    assert wharf["results"][1]["count"] == 15
    regular = page.split("<h4>Summer Timetable")[0] + "<h4>Fares Info<span></span></h4></html>"
    assert probe(0, regular)["meta"]["total"] == 1
    later = cli.parse(page, "Manly Wharf 2", "Weekdays", date(2027, 2, 1))
    assert later[-1]["past_end_month"]
    probe(2, page, "unknown weekday")
    probe(2, page, "manly holidays")
    probe(6, "")
    for old, new in (("</html>", ""), ("2027", "2024"), ("Wharf 2", "Wharf 1"),
                     ("<tr>", ""), ("<td>11</td>", "<td>61</td>"),
                     ("Weekdays", "Friday"), ("<td>6</td>", "<td>7</td>"),
                     ("<html>", '<html><a rel="next">'),
                     ("<html>", "<html><a class='next' href='/2'>&rarr;</a>")):
        assert old in page
        probe(6, page.replace(old, new, 1))
    probe(4, page, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, page, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, page, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
