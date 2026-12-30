#!/usr/bin/env python3
"""Test incomplete panels, filtering and network failures without calling AA."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures


def run(code, *args, page=SAMPLE, error=None, final=cli.URL):
    with patch.object(cli, "REGIONS", ("Southland",)), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final), side_effect=error):
        result = cli.read([*args, "--json"])
    assert result.get("error", {}).get("code", 0) == code, result
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not result["results"]
    return result


def check():
    fixtures()
    for region in ("Hawke’s Bay", "Hawkes Bay"):
        assert cli.fold(region) == cli.fold("Hawke's Bay")
    run(2, "--region", "’")
    data = run(0, "--region", "south", "--mobile")
    assert data["meta"]["page_date"] is None and data["meta"]["holiday_hours_url"].endswith("hours/")
    assert data["meta"]["time_zone"] == "Pacific/Auckland" and data["meta"]["paging_complete"]
    assert data["meta"]["returned"] == 1 and data["meta"]["total_outlets"] == 2
    assert run(0, "--town", "to´tara")["results"] == data["results"]
    assert run(0, "--town", "totara")["results"] == data["results"]
    assert len(run(0, "--region", "Southland")["results"]) == 2
    city = SAMPLE.replace("Example Arcade", "10 Thames Street, Mt Example, Ōtautahi 8011")
    for query in ("Otautahi", "Mount–Example", "Mt. Example"):
        assert run(0, "--town", query, page=city)["results"][0]["town"] == "Sampletown"
    run(2, "--town", "Thames", page=city)
    mount = SAMPLE.replace("Sampletown", "Mt Example")
    for query in ("Mount", "Mt.", "Mount Example"):
        assert run(0, "--town", query, page=mount)["results"][0]["town"] == "Mt Example"
    assert cli.fold("Tasman / Nelson / Marlborough") == cli.fold("Tasman, Nelson, Marlborough")
    assert run(0, "--town", "Auckland", page=city.replace("Ōtautahi", "Auckland City"))["results"]
    damaged = SAMPLE.replace("Sampletown", "Sample&#65533;town")
    assert run(0, "--region", "Southland", page=damaged)["meta"]["partial"]
    run(2, "--town", "Otautahi", "--mobile", page=city)
    run(6, "--mobile", final=cli.URL + "archive/")
    run(6, "--mobile", page=SAMPLE.replace("</html>", "<link REL = 'alternate Next'></html>"))
    for link in ("<link rel=next href=/more>", "<a rel='ne&#120;t' href='/more'>More</a>"):
        run(6, "--mobile", page=SAMPLE.replace("</html>", link + "</html>"))
    damaged = SAMPLE.replace("Example Arcade", "Example &#65533; Arcade")
    partial = run(0, "--region", "Southland", page=damaged)
    assert partial["results"] == data["results"] and "Skipped 1" in partial["meta"]["notice"]
    assert "Sampletown" in partial["meta"]["notice"]
    run(6, "--town", "Sampletown", page=damaged)
    run(2)
    run(2, "--town", "unknown")
    run(2, "--region", "unknown")
    run(2, "--town", " ", "--mobile")
    run(2, "--town", "Sampletown", "--mobile")
    run(6, "--mobile", page="")
    for field in ("Hours", "Address", "9am - 4pm Mon - Fri", "Example Arcade", "AA Centre"):
        partial = run(0, "--mobile", page=SAMPLE.replace(field, "", 1))
        assert partial["meta"]["partial"] and "Sampletown" in partial["meta"]["notice"]
        assert partial["results"] == data["results"]
    extra = SAMPLE[SAMPLE.index('<h3 class='):SAMPLE.index('<h4>')].replace("Sampletown", "Thirdtown")
    expanded = SAMPLE.replace("<h4>", extra + "<h4>")
    assert run(0, "--town", "Thirdtown", page=expanded)["meta"]["total_outlets"] == 3
    for field in ("</html>", "Important information", "data-cmp-hook-accordion",
                  "Scheduled Visits", "Expand All"):
        run(6, "--mobile", page=SAMPLE.replace(field, "", 1))
    run(6, "--mobile", page=SAMPLE.replace("Sampletown - AA Centre", "Tōtara Bay - AA Mobile Unit"))
    run(6, "--mobile", page=SAMPLE.replace("</html>", '<div data-cmp-hook-accordion="panel"></div></html>'))
    run(4, "--mobile", error=cli.nzfetch.Blocked("403"))
    run(5, "--mobile", error=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(4, "--mobile", error=limited)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    check()
    print("[PASS] fixture scope, stale visit visibility, hours and errors")
