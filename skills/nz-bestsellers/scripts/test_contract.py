#!/usr/bin/env python3
"""Offline weekly bestseller, filtering and failure checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/chart.html").read_text(encoding="utf-8")


def invoke(code, response, *args):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = (response.encode(), "text/html", cli.SOURCE)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def fixture():
    # Extend a single factual row with invented books to test all 30 positions.
    header, rest = SAMPLE.split("<h2>")
    head, tail = rest.split("</table>")
    sections = []
    for index, category in enumerate(cli.CATEGORIES.values()):
        rows = "".join(f"<tr><td>{r}</td><td>97812345678{index}{r}</td><td>Title {r}</td>"
                       "<td>Writer</td><td>Press</td><td>$12.00</td></tr>" for r in range(2, 6))
        section = head.replace("NZ Fiction - Adults", category).replace("</tbody>", rows + "</tbody>")
        if index:
            section = section.replace("The Flying Girls", "Sample").replace("9781869718534", f"97812345678{index}1")
        sections.append("<h2>" + section + "</table>")
    return header + "".join(sections) + tail


@patch.object(cli, "today", return_value=date(2026, 12, 24))
def check_fixture(clock):
    page = fixture()
    data = invoke(0, page)
    assert data["meta"]["source_total"] == len(data["results"]) == 30
    assert data["meta"]["week_ending"] == "2026-12-12" and data["meta"]["age_days"] == 12
    assert data["meta"]["warning"] and data["meta"]["currency"] == "NZD"
    row, = invoke(0, page, "--query", "9781869718534")["results"]
    assert row["title"] == "The Flying Girls" and row["rank"] == 1 and row["price_nzd"] == "37.99"
    assert len(invoke(0, page, "--category", "nz-fiction")["results"]) == 5
    assert len(invoke(0, page, "--query", "Writer")["results"]) == 24
    for args in (("--query", "missing"), ("--query", " "), ("--category", "bad")):
        invoke(2, page, *args)
    invoke(6, "")
    invoke(6, SAMPLE)
    for old, new in (("NZ Fiction - Adults", "Other"), ("$37.99", "37"), ("<td>2", "<td>3"),
                     ("9781869718534", "9781234567802"), ("</table>", ""), ("<td>Press</td>", ""),
                     ("12th", "13th"), ("<h1>", '<a rel="next">Next</a><h1>')):
        invoke(6, page.replace(old, new))
    clock.return_value = date(2026, 12, 13)
    assert "warning" not in invoke(0, page)["meta"]
    clock.return_value = date(2026, 12, 11)
    invoke(6, page)
    clock.return_value = date(2027, 1, 10)
    invoke(6, page)


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] weekly charts, ranks, dates, currency, filters and failures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
