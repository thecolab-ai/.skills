#!/usr/bin/env python3
"""Offline source fixtures and one bounded live request."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


def check_fixture():
    page = (FIXTURES / "branch.html").read_text()
    args = ("hours", "example-library")
    with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        assert invoke("hours", "../")[0] == 2 and not fetch.called
        code, data = invoke(*args)
        assert not code and data["meta"]["latest_data"] == "2026-10-11T21:35:04+00:00"
        branch, = data["results"]
        assert branch["hours_note"] == "Closed public holidays"
        assert branch["weekly"][4]["hours"] == "9 am – 12 pm 1 pm – 4 pm"
        for bad in ("", page[:-10], page.replace("Sunday", "Monday"), page.replace("Closed", "", 1),
                    page.replace("example-library", "unexpected"), page.replace("Address", "Other")):
            fetch.return_value = bad
            assert invoke(*args)[0] == 6
    holiday = """<strong>holiday break from December 2026 to January 2027.</strong>
    <h3>Opening hours at these locations</h3><ul><li>Example</li></ul>
    <table><thead><tr><th>Date</th><th>Opening hours</th></tr></thead><tbody>
    <tr><td>Thursday 31 December</td><td>Morning</td></tr>
    <tr><td>Friday 1 January</td><td>Closed</td></tr></tbody></table>
    <h3>Opening hours at all other locations</h3><p>All other libraries follow normal hours</p><figure>"""
    assert cli.holidays(holiday)[0]["special_hours"][1]["hours"] == "Closed"
    directory = '<ul class="locations-list"></ul><div itemprop="articleBody"><ul class="locations-list"><li><a href="https://libraries.tas.gov.au/locations/test/">Test</a></li></ul>'
    assert cli.directory(directory)[0]["branch_id"] == "test"
    for func, bad in [(cli.holidays, holiday.replace("Friday 1", "Saturday 2")),
                      (cli.directory, directory + '<a rel="next">Next</a>')]:
        try:
            func(bad)
        except ValueError:
            continue
        raise AssertionError("incomplete page accepted")
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            code, data = invoke("branches")
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: source rows, filters and failures")
    code, data = invoke("branches")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["returned"] == len(data["results"]) > 0
    print(f"[PASS] live: {len(data['results'])} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
