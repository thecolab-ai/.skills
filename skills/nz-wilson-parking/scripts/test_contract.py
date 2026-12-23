#!/usr/bin/env python3
"""Exercise missing hours, misaligned payment rates and source errors."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import INDEX, SITE_PATH, PAGE, fixtures


def run(code, page=PAGE, command="rates", query=SITE_PATH, error=None):
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=error) as get:
        result = cli.read([command, query, "--json"])
    assert result.get("error", {}).get("code", 0) == code, result
    assert result["meta"]["source_url"].startswith(cli.ROOT) and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not result["results"]
    if query in ("../a/b", " "):
        get.assert_not_called()
    return result


def check_dates():
    stamp = "<lastmod>2026-04-04T01:00:00+00:00</lastmod>"
    for replacement in ("", "<lastmod>bad</lastmod>", "<lastmod>2026-04-04T01:00:00</lastmod>"):
        xml = INDEX.replace(stamp, replacement)
        other = run(0, xml, "search", "east")
        assert other["results"][0]["page_modified"] == "2026-04-06T00:00:00+00:00"
        assert not other["meta"].get("partial")
        both = run(0, xml, "search", "test")
        assert both["meta"]["partial"] and both["meta"]["returned"] == 2
        assert both["results"][0]["page_modified"] is None


def check_heading():
    page = PAGE.replace('<section><h5 class="mb-3">Parking Rates',
                        '<section id="parkingServiceBlock-accordion"><h5 class="mb-3">Car Park Details')
    page = page.replace("About Car Park", "Car Park Details").replace("Opening Hours", "Hours of Operation")
    result = run(0, page)
    assert result["meta"]["park_details"] == "Cashless"
    assert result["results"][1]["bands"][0]["prices"] == {"ParkMate": "$1.25", "Machine": "$2.50"}


def check_wrapped_row(wrapper):
    start = PAGE.index('<div class="flex-1 font-weight-bold parkingServiceBlock-item-title"><span>')
    casual = PAGE[start:PAGE.index("</section>")]
    row = next(line for line in casual.splitlines() if "Half hour" in line)
    wrapped = casual.replace(row, wrapper.format(row))
    result = run(0, PAGE.replace(casual, wrapped + casual.replace("Casual", "Night")))
    assert result["meta"]["partial"] and result["meta"]["skipped_products"][0].startswith("Casual (")
    assert [r["product"] for r in result["results"]] == ["Monthly", "Night"]


def check():
    check_dates()
    check_heading()
    for wrapper in ("<del>{}</del>", "<div hidden>{}</div>"):
        check_wrapped_row(wrapper)
    fixtures()
    m = run(0)["meta"]
    assert m["currency"] == "NZD" and m["effective_date"] is None
    assert m["time_zone"] == "Pacific/Auckland" and m["paging_complete"]
    assert m["total"] == 2 and m["park_details"] == "Cashless"
    match = run(0, INDEX, "search", "road CBD")
    assert match["results"][0]["key"] == SITE_PATH and match["meta"]["total"] == 2
    for bad in ["", INDEX[:-15], INDEX.replace("urlset", "sitemapindex"),
                INDEX.replace("/other/", "/other/park/")]:
        run(6, bad, "search", "test")
    run(2, INDEX, "search", "missing")
    run(2, INDEX, "search", " ")
    run(2, query="../a/b")
    run(6, query="test/east/other")
    run(6, "")
    for field in ("</html>", "Cashless", "Machine", "Parking Rates", "Maximum", "Monday</div>",
                  "About Car Park", "Opening Hours", "$9.50", '<div class="cell-w">$2.50</div>',
                  "parkingServiceBlock-item-title", "canonical"):
        run(6, PAGE.replace(field, "", 1))
    run(6, PAGE.replace("ParkMate", "Machine"))
    run(6, PAGE.replace("Tuesday", "Monday"))
    run(6, PAGE.replace("$8.25", "unknown"))
    run(0, PAGE.replace("About Car Park", "Car Park Details").replace("Opening Hours", "Hours of Operation"))
    run(0, PAGE.replace("Opening Hours", "Hours of Operations"))
    free = PAGE.replace("Half hour", "0 - 20mins FREE").replace("$1.25</div>", "</div>").replace("$2.50", "")
    bands = run(0, free)["results"][1]["bands"]
    assert bands[0] == {"label": "0 - 20mins FREE", "prices": {"ParkMate": None, "Machine": None}}
    assert bands[1]["prices"]["Machine"] == "$9.50"
    run(6, free.replace('<div class="cell-w"></div>', "", 1))
    run(6, free.replace("FREE", ""))
    run(6, PAGE.replace("Open all day", "", 1))
    typo = run(0, PAGE.replace("Saturday", "Sauturday"))["meta"]
    kilbirnie = PAGE.replace("Opening Hours", "Hours of operation").replace("About Car Park", "Cark Park Details")
    variant = run(0, kilbirnie.replace("Saturday", "Sauturday"))["meta"]
    assert variant["missing_days"] == ["Saturday"] and variant["park_details"] == "Cashless"
    assert typo["opening_hours"]["Sauturday"] == ["Closed"] and "Saturday" not in typo["opening_hours"]
    assert typo["partial"] and typo["missing_days"] == ["Saturday"] and "Saturday" in typo["note"]
    weekdays = run(0, "\n".join(line for line in PAGE.splitlines() if "Saturday" not in line and "Sunday" not in line))
    assert weekdays["meta"]["missing_days"] == ["Saturday", "Sunday"]
    assert not m["partial"] and not m["missing_days"]
    grouped = "\n".join(line for line in PAGE.splitlines()
                        if not any(day + "</div>" in line for day in cli.DAYS[1:]))
    grouped = grouped.replace("Monday</div>", "Mon - Sun</div>")
    grouped = grouped.replace("About Car Park", "Car park Details").replace("Parking Rates", "Parking Rates ")
    whole_week = run(0, grouped)["meta"]
    assert whole_week["opening_hours"] == {"Mon - Sun": ["Open all day"]} and not whole_week["partial"]
    start = PAGE.index('<div class="flex-1 font-weight-bold parkingServiceBlock-item-title"><span>')
    casual = PAGE[start:PAGE.index("</section>")]
    broken = casual.replace("Casual", "Night").replace('<div class="cell-w">$2.50</div>', "")
    mixed = run(0, PAGE.replace(casual, broken + casual))
    assert mixed["meta"]["partial"] and mixed["meta"]["total"] == 3 and mixed["meta"]["returned"] == 2
    assert mixed["meta"]["skipped_products"] == ["Night (Misaligned rate)"]
    assert [r["product"] for r in mixed["results"]] == ["Monthly", "Casual"]
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    assert run(2, error=missing)["error"]["type"] == "invalid_input"
    run(5, command="search", query="road", error=missing)
    missing.asked_to_wait = True
    run(5, error=missing)
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(4, error=limited)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    check()
    print("[PASS] fixture sitemap, methods, conditions and failures")
