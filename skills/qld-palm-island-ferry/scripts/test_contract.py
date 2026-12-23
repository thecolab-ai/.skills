#!/usr/bin/env python3
"""Offline Palm Island timetable and failure checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixture
from contract_test import audit_skill


def probe(expected, page, mode="December 24", failure=None):
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--day", mode, "--json"])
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
    assert found["meta"]["total"] == 3 and found["meta"]["returned"] == 2
    assert found["meta"]["latest_data"] == "2026-12-22T11:51:16+10:30"
    assert [r["depart_palm_island"] for r in found["results"]] == ["10.00am", "3.00pm"]
    closed = probe(0, page, "december 25")["results"][0]
    assert closed["notice"] and closed["depart_townsville"] is None
    disputed = page.replace("December", "January").replace("January 24", "January 29").replace(
        "3.00pm", "3.15pm").split("<tr><td>January 25")[0] + "</tbody>" + page.split("</tbody>")[1]
    disputed = disputed.replace("</html>", f'<a href="{cli.JANUARY}">PDF</a></html>')
    assert cli.CONFLICT in probe(0, disputed, "January 29")["meta"]["warning"]
    other = disputed.replace("January 29", "January 25").replace("1.00pm", "12.00pm").replace("3.15pm", "2.15pm")
    warning = probe(0, other, "January 25")["meta"]["warning"]
    assert "7.30am" in warning and "9.30am" in warning and "January 29" not in warning
    probe(2, page, "unknown")
    probe(2, page, "December 26")
    probe(6, "")
    for old, new in (("</html>", ""), ("2026-12", "2999-12"), ("Thursday", "Friday"),
                     ("<td>", "<th>"), ("<table>", ""), ("NO SERVICE", ""),
                     ("Depart Palm Island", "Depart Townsville"), ("8.15am", "8.75am"),
                     ("no cold freight", "cold freight"), ("dateModified", "other"),
                     ("<html>", '<html><a rel="next">')):
        assert old in page
        probe(6, page.replace(old, new, 1))
    probe(4, page, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, page, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, page, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
