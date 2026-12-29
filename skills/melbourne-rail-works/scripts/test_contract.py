#!/usr/bin/env python3
"""Offline group, missing days, conflicting spans, stale dates and fetch failures."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import LILY, CRAN, fixtures


def check(code, name="Glen Waverley", page=LILY, failure=None, now="2026-12-23"):
    out = io.StringIO()
    with patch.object(cli, "fetch_text", return_value=page, side_effect=failure), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.return_value = datetime.fromisoformat(now)
        assert cli.main([name, "--json"]) == code, out.getvalue()[:360]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_redirects():
    url = cli.URL + "/" + cli.GROUPS["Sandringham"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url + "/")):
        assert cli.fetch_text(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url.rsplit("/", 1)[0])):
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "Redirect" in str(exc)
        else:
            raise AssertionError("Redirect to parent page accepted")


if __name__ == "__main__":
    check_redirects()
    # The source states the absence of planned works in a real table row.
    result = check(0, "Lilydale")
    assert result["results"][0]["changes"] == [] and result["results"][1]["changes"]
    assert "No planned disruptions" in result["meta"]["warning"]
    mernda = (Path(__file__).resolve().parents[1] / "tests/fixtures/Mernda-week.html").read_text()
    assert cli.current("Mernda", mernda)["changes"] == []
    empty = LILY.split("<tbody>")[0] + "<tbody></tbody>" + LILY.split("</tbody>", 1)[1]
    check(6, page=empty)
    check(6, page=LILY.replace("No planned disruptions.", "&nbsp;", 2))
    check(6, page=LILY.replace("No planned disruptions.", "", 1))
    check(6, page=LILY.replace("</tbody>", "<td>Replacement buses</td></tbody>", 1))
    check(6, page=LILY.replace("</tbody>", "", 1))
    check(6, page=LILY.replace("<html>", "<html><link rel=next>", 1))
    check(6, page=LILY.replace("<tr>", "<other>"))
    check(6, page=empty.replace("</tbody>", "unavailable</tbody>"))
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    assert check(0, "SUNBURY", CRAN)["results"][0]["passengers"].startswith("Cranbourne")
    duplicate = CRAN.replace('"value": "Sunbury passengers"', '"value": "Cranbourne and Pakenham passengers"')
    assert duplicate != CRAN
    check(6, "Sunbury", duplicate)
    assert check(0, page=LILY.replace("Four-week forecast", "<strong>Four-week forecast</strong>"))["meta"]["total"] == 6
    grouped = check(0, "“Glēn—Waverley Line”")["results"][2]["changes"][1]
    assert len(grouped["notices"]) == 4 and len(grouped["links"]) == 4
    spaced = LILY.replace("</p><p>", r"</p>\n  <p>")
    assert check(0, page=spaced)["results"][2]["changes"][1] == grouped
    glen = grouped["notices"][1]
    assert "Richmond and Glen Waverley" in glen["text"] and "10 January" in glen["links"][0]["label"]
    broken = LILY.replace("https://transport.vic.gov.au/disruptions/", "unexpected/", 1)
    partial = check(0, page=broken)
    assert partial["meta"]["skipped"] == 1 and "Wednesday cell, notice 1" in partial["meta"]["warnings"][0]
    assert partial["results"][2]["changes"][1]["notices"] == grouped["notices"][1:]
    weekly = LILY.replace("<td>No planned disruptions.</td>" * 2,
                          "<td>Monday</td><td>Bus</td></tr><tr><td>Tuesday</td><td></td>", 1)
    partial = check(0, page=weekly)
    assert partial["meta"]["skipped"] == 1 and "this week row 2" in partial["meta"]["warnings"][0]
    assert partial["results"][0]["changes"][0]["text"] == "Monday | Bus"
    check(6, page=weekly.replace("Bus</td>", "</td>"))
    check(6, page=LILY.replace("No planned disruptions.", "Offline", 1))
    add = '<a href="/replacement">Bus tracking</a><h2>Other helpful resources</h2>'
    buses = LILY.replace("Replacement buses</h2>", "Replacement buses</h2>" + add)
    assert check(0, page=buses)["meta"]["page_notes"]["replacement_buses"]["links"][0]["url"].endswith("/replacement")
    padded = LILY.replace(">No planned disruptions.</td>", "><p>&nbsp;</p><p>No planned disruptions.</p></td>")
    padded = LILY.split("</main>")[0] + "</main>" + padded.split("</main>")[1]
    assert check(0, page=padded)["results"][1]["changes"][0]["text"] == "No planned disruptions."
    invalid_bus = buses.replace('href="/replacement"', 'href="unknown"')
    assert "bus resources" in check(0, page=invalid_bus)["meta"]["warnings"][0]
    no_cell = LILY.replace('>No planned disruptions.</td></tr><tr><td>Tuesday', '></td></tr><tr><td>Tuesday', 1)
    result = check(0, page=no_cell)
    assert result["meta"]["page_notes"]["unavailable_periods"] == ["28 December to 3 January"]
    assert result["meta"]["total"] == 6 and result["meta"]["returned"] == 5
    with patch.object(cli, "run", return_value=result), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["Lilydale"]) == 0
    assert "5 of 6 tables" in out.getvalue() and "Skipped entries 1" in out.getvalue()
    check(2, "unknown")
    check(2, "")
    check(6, "Mernda")
    check(6, page="")
    check(6, page=LILY.rstrip()[:-7])
    assert "do not align" in check(0, "Glén–Waverley", now="2026-12-28")["meta"]["warning"]
    assert "eight days" in check(0, now="2027-01-20")["meta"]["warning"]
    for old, new in (("25 January to 31 January", "x"), ("Saturday</td>", "Friday</td>"),
                     ("Service change", "other"), ("rowspan", "colspan"), ("What's changing", "x"),
                     ("28 December", "29 December"), ("2026-12-20", "2027-12-20"),
                     ("<html>", '<a rel="next">Next</a>')):
        assert old in LILY
        check(6, page=LILY.replace(old, new, 1))
    check(4, failure=cli.nzfetch.Blocked("403"))
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
