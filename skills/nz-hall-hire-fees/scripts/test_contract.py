#!/usr/bin/env python3
"""Offline CLI contract and fee table tests."""
import re
from pathlib import Path

import cli
from smoke_test import FIXTURES, check_fixtures, invoke
from contract_test import run_contract_test


def check_missing_fees():
    for council in cli.SOURCES:
        page = (FIXTURES / (council + ".html")).read_text()
        blank = re.sub(r"<tr>\s*<td\b.*?</tr>", "", page, flags=re.S)
        invoke(council, blank, 6)
        invoke(council, "Maintenance", 6)
        invoke(council, page.replace("</html>", '<link rel="alternate next"></html>'), 6)

    ruapehu = (FIXTURES / "ruapehu.html").read_text()
    invoke("ruapehu", ruapehu.replace("</table>", ""), 6)
    source = (FIXTURES / "kapiti.html").read_text()
    pattern = r"<tr>\s*<td>(?!</td>).*?</tr>"
    invoke("kapiti", re.sub(pattern, "", source, flags=re.S), 6)
    mixed = invoke("kapiti", re.sub(pattern, "", source, count=2, flags=re.S))
    assert len(mixed["results"]) == 4 and mixed["meta"]["partial"]
    assert mixed["meta"]["skipped"] == ["Hall hire / per hour / missing fee rows"]
    # A header-only hourly table must not hide verified charges from the separate extras table.
    no_hourly = re.sub(r"<tr>\s*<td>.*?</tr>", "", source, count=3, flags=re.S)
    extras = invoke("Kāpiti", no_hourly)
    assert extras["results"] == mixed["results"] and extras["meta"]["partial"]
    assert extras["meta"]["skipped"] == ["Hall hire / unknown unit / missing fee rows"]


def check_council_names_and_rows():
    for council, (owner, url) in cli.SOURCES.items():
        page = (FIXTURES / (council + ".html")).read_text()
        rows = invoke(council, page)["results"]
        full = "“" + owner.replace(" ", "–").replace("ā", "a") + "”"
        assert invoke(full, page)["results"] == rows
        invoke(council, page.replace("</html>", '<a href="?page=2">Next</a></html>'), 6)
        invoke(council, page.replace("<td", '<td rowspan="2"', 1), 6)
        assert invoke(council, page.replace("<td", '<td rowspan = "1"', 1))["results"] == rows
        invoke(council, page, 6, final=url + "?year=old")
        for bad in ("$15.25</td><td>extra", "$15.2\ufffd"):
            result = invoke(council, page.replace("$15.25", bad, 1))
            assert result["results"] == rows[1:]
            assert result["meta"]["skipped_count"] == 1 and rows[0]["charge"] in result["meta"]["skipped"][0]
        if council == "mackenzie":
            invoke(council, page.replace(">-</td>", ">-</td><td>extra</td>", 1), 6)
            priced = invoke(council, page.replace(">-</td>", ">$10</td>", 1))["results"]
            assert priced[4]["fee_nzd"] == "$10" and "Kitchen" in priced[4]["charge"]
            assert rows[4]["basis"] == "Community Board Room (per hour) (Kitchen for cup of tea/coffee per use, zip and mugs included)"
        if council == "ruapehu":
            invoke(council, page.replace("$15.25", "pending"), 6)


if __name__ == "__main__":
    check_council_names_and_rows()
    check_missing_fees()
    for council in cli.SOURCES:
        prior = invoke(council, (FIXTURES / (council + ".html")).read_text(), year=2028)["meta"]
        assert prior["latest_data"] == "2026/27" and "Old fee year" in prior["conditions"]

    assert cli.plain("Hawke’s Bāy–2026") == cli.plain("Hawkes Bay 2026")
    assert cli.plain(" \u200b’ ") == ""

    check_fixtures()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
