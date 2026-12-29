#!/usr/bin/env python3
"""Offline checks for headings, price tiers and the package matrix."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixture, fixture_page
from contract_test import run_contract_test


def check():
    fixture()
    page = fixture_page()

    def invoke(code, *args, source=page):
        output = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[source]), redirect_stdout(output):
            assert cli.main([*args, "--json"]) == code, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert data["error"]["code"] == code and data["results"] == []
        return data

    pair = page.replace("Electric Bike Diagnostics", "Bike’s").replace("Electric Bike Tyre/Tube Change (Hub Motors)", "Bikes")
    hits = invoke(0, "--query", "bikés", source=pair)
    assert {"Bike’s", "Bikes"} <= {r["name"] for r in hits["results"]}
    prices = invoke(0, "--query", "e-bike firmware")
    assert prices["meta"]["ebike_club_prices"] == {"Add-ons": "$39", "Electronic": "$40"}
    assert prices["meta"]["returned"] == 2 and not prices["meta"]["partial"]
    assert invoke(0, "--query", "tune up")["results"][0]["club_price"] == "$89"
    assert invoke(0, "--query", "Standard+")["meta"]["returned"] == 1
    invoke(2, "--query", "missing")
    invoke(2, "--query", "")
    invoke(2, "--page", "2")
    for bad in ("", page[:-10], page.replace("With Service", "Sale"), page.replace("NZD", "AUD"),
                page.replace("Excl. all Parts", "Other"), '<a rel="next">Next</a>' + page,
                "<link href='?p=2' rel=next>" + page, '<a href="?p=2"><span>Next</span></a>' + page):
        invoke(6, source=bad)
    for old, new, count in (("$89", "FREE", 9), ("$120/hr", "$120 per", 9),
                            ("$80", "&#xfffd;", 9), ("$15", "$15-$20", 9),
                            ('aria-label="Included"', 'aria-label=""', 10)):
        changed = page.replace(old, new, 1)
        data = invoke(0, source=changed)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["returned"] == count
        if count == 10:
            assert all("Service Report" not in p["features"] for p in data["results"][:4])
    styled = page.replace('class="service-options"', 'class="service-options sale"', 1)
    assert invoke(0, source=styled)["meta"]["verified_prices"] == 10
    missing = page.replace('class="service-options"', "", 1)
    kept = invoke(0, "--query", "Packages", source=missing)
    assert kept["meta"]["partial"] and kept["meta"]["returned"] == 4
    assert kept["meta"]["verified_prices"] == 9 and "Electric Bike Add On" in kept["meta"]["skipped"][0]
    invoke(6, source=page.replace('class="service-addons-header"', ""))
    invoke(6, "--query", "diagnostics", source=page.replace("$120/hr", ""))
    for error, code in ((cli.nzfetch.FetchError("down"), 5), (cli.nzfetch.Blocked("403"), 4),
                        (cli.nzfetch.RateLimited("429", retry_after="15"), 4)):
        assert invoke(code, source=error)["error"].get("retry_after") == error.retry_after


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
