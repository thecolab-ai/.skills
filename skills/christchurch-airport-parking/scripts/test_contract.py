#!/usr/bin/env python3
"""Check all rate bands before filtering, including changes outside a selected park."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures


def run(code, park="long-stay", page=SAMPLE, error=None):
    with patch.object(cli, "fetch_text", return_value=page, side_effect=error) as get:
        result = cli.read(["--park", park, "--json"])
    assert result.get("error", {}).get("code", 0) == code, result
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code == 2:
        get.assert_not_called()
    if code:
        assert not result["results"]
    return result


def check():
    fixtures()
    data = run(0)
    assert data["meta"]["currency"] == "NZD" and data["meta"]["page_date"] is None
    assert data["meta"]["time_zone"] == "Pacific/Auckland" and data["meta"]["paging_complete"]
    assert data["meta"]["returned"] == 9 and data["meta"]["total_bands"] == 43
    assert all(r["car_park"] == "Long Stay" for r in data["results"])
    assert run(0, "“Lōng–Stay”")["results"] == data["results"]
    for alias, key in (("Park & Ride", "park-and-ride"), ("Express Park", "express"),
                       ("Orchard Road car park", "orchard-road"), ("Short Stay", "short-stay")):
        assert run(0, alias)["results"] == run(0, key)["results"]
    notes = "<p><strong>Please note:</strong></p><p>- A fee applies.<br />- Cards &amp; cash.</p>"
    assert run(0, page=SAMPLE.replace("</html>", notes + "</html>"))["meta"]["payment_notes"] == [
        "A fee applies.", "Cards & cash."]
    assert data["meta"]["payment_notes"] == []
    damaged = SAMPLE.replace("$10.50", "unknown", 1).replace("</html>", notes + "</html>")
    out = io.StringIO()
    with patch.object(cli, "fetch_text", return_value=damaged), redirect_stdout(out):
        assert cli.main(["--park", "express"]) == 0
    assert "Skipped 1" in out.getvalue() and "Express Park | 0-15 min | Unverified" in out.getvalue()
    assert "Cards & cash." in out.getvalue()
    run(6, page=SAMPLE.replace("<table>", "<table hidden>", 1))
    run(6, page=SAMPLE.replace("<tbody>", "<tbody>Extra fee", 1))
    run(6, page="<template>" + SAMPLE + "</template>")
    run(2, "airport")
    run(2, "")
    run(6, page="")
    run(6, page=SAMPLE.replace("</html>", "<link rel='next'></html>"))
    run(6, page=SAMPLE.replace("</html>", '<a href="/page/2" rel="nofollow next">Next</a></html>'))
    run(6, page=SAMPLE.replace("Drive-up rates</td>", "Drive-up rates</td><th>Conditions</th>", 1))
    for old, new in (("$10.50", "<del>$10.50</del>"), ("$10.50", ""), ("0-15 min", ""),
                     ("$10.50", "$1<br>0.50"), ("$10.50</td>", "$10.50</td><th>Weekends only</th>"),
                     ("<td>$10.50</td>", ""), ("$10.50", "<span hidden>$10.50</span>"),
                     ("+", ""), ("or part thereof", ""), ("per day", "")):
        page = SAMPLE.replace(old, new, 1)
        partial = run(0, "express", page)
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total_bands"] == 43
        assert meta["returned"] == 11 and meta["skipped"][0]["car_park"] == "Express Park"
        assert meta["skipped"][0]["expected_length_of_stay"] not in [
            r["length_of_stay"] for r in partial["results"]]
        assert run(0, page=page)["results"] == data["results"]
    first, rest = SAMPLE.split("</table>", 1)
    damaged = first.replace("$", "TBC") + "</table>" + rest
    assert run(6, "express", damaged)["meta"]["skipped_count"] == 12
    assert run(0, page=damaged)["meta"]["partial"]
    run(6, page=SAMPLE.replace("$", "TBC"))
    for field in ("</html>", "Length of stay", "Drive-up rates", "<td>", "</tr>",
                  "Express Park", "Your Guide", "</table>"):
        run(6, page=SAMPLE.replace(field, "", 1))
    for extra in ("Valid until 1 January", "<table></table>", "See next page"):
        run(6, page=SAMPLE.replace("</table>", "</table>" + extra, 1))
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(4, error=limited)["error"]["retry_after"] == "120"


def check_redirects():
    url = cli.URL
    body = SAMPLE.encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", url.rstrip("/"))):
        assert cli.fetch_text(url) == body.decode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", url + "archive/")):
        try:
            cli.fetch_text(url)
        except ValueError:
            pass
        else:
            raise AssertionError("Unexpected redirect accepted")


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    check()
    print("[PASS] fixture price grid, completeness, filters and failures")
