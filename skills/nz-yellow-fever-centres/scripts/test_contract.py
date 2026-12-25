#!/usr/bin/env python3
"""Hostile cases for the Health NZ yellow fever vaccination directory."""
import json
import subprocess
import sys

import cli
from smoke_test import PAGE, ROOT, fixtures, sample
from contract_test import run_contract_test


def tests():
    fixtures()
    for name in ("Hawke’s Bay", "Hawke‘s Bay", "Hawkeʼs Bay", "Hawkes Bay"):
        assert cli.plain(name) == cli.plain("Hawke's Bay")
    for value in ("", " ", "No such place"):
        assert sample("--find", value)["error"]["code"] == 2
    proc = subprocess.run([sys.executable, cli.__file__, "--page", "2", "--json"],
                          capture_output=True, timeout=5)
    assert proc.returncode == 2 and json.loads(proc.stdout)["error"]["code"] == 2
    for bad in ("", "blocked", PAGE[:-10], PAGE.replace("Vaccinating centre", "Address"),
                PAGE.replace("registered patients", "anyone"), PAGE.replace("2024-02-29", "2024-02-28"),
                PAGE.replace("2024", "2996"),
                "<a rel='next'>" + PAGE, "<a class='next' href='/centres/2'>&rarr;</a>" + PAGE, PAGE.replace("</table>", "", 1)):
        assert sample(page=bad)["error"]["code"] == 6
    for change in (PAGE.replace("<td>Second Street</td>", ""), PAGE.replace("Second Street", ""),
                   PAGE.replace("<tr><td>Central", "<tr hidden><td>Central"),
                   PAGE.replace("Second Street", "<s>Second Street</s>")):
        data = sample(page=change)
        assert data["meta"]["partial"] and data["meta"]["returned"] == 3
        assert data["meta"]["skipped_count"] == 1 and "Central Centre" in data["meta"]["skipped"][0]
        assert sample("--find", "Central Centre", page=change)["error"]["code"] == 6
    notice = "Elsewhere does not currently have any authorised yellow fever vaccination centres."
    for change, term, count in (
            (PAGE.replace('id="elsewhere"', 'id="elsewhere" hidden'), "Elsewhere", 1),
            (PAGE.replace('id="example"', 'id="example" hidden'), "Sample Region", 3),
            (PAGE.replace('<div class="accordion-item"', '<div hidden class="accordion-item"', 1),
             "Sample Region", 3),
            (PAGE.replace('class="accordion-body"', 'class="accordion-body" hidden', 1), "Sample Region", 3),
            (PAGE.replace(notice, "Elsewhere information temporarily unavailable."), "Elsewhere", 1),
            (PAGE.replace("not currently", "now"), "Elsewhere", 1),
            (PAGE.replace(notice, f"<del>{notice}</del>"), "Elsewhere", 1),
            (PAGE.replace("<tbody>", "<tbody hidden>", 1), "Central", 2),
            (PAGE.replace("<table>", '<table style="display:none">'), "Tāone", 1)):
        data = sample(page=change)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == count
        assert data["meta"]["returned"] == 4 - count and term in data["meta"]["skipped"][0]
        assert sample("--find", term, page=change)["error"]["code"] == 6
    assert sample()["meta"]["updated_days_ago"] > 0
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="25"), 4)):
        failure = sample(page=exc)
        assert failure["error"]["code"] == code and not failure["results"]
        if exc.retry_after:
            assert failure["error"]["retry_after"] == "25"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    tests()
    raise SystemExit(run_contract_test(ROOT))
