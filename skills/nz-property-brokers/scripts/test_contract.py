#!/usr/bin/env python3
"""Verify rental card parsing and fail-closed page checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/page.html").read_text(encoding="utf-8")
ARGS = ["--region", "waikato", "--page", "2"]


def check(reply, code=0, args=ARGS):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith(cli.BASE)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"]
    return data


def check_fixtures():
    assert check(PAGE.replace("Waikato", "Hawke’s Bay"), args=["--region", "Hawkes Bay", "--page", "2"])["meta"]["region"] == "hawkes-bay"
    data = check(PAGE)
    meta = data["meta"]
    assert meta["publisher"] == cli.OWNER and meta["source_url"] == cli.BASE + "/waikato?page=2"
    assert meta["total"] == 16 and meta["paging_complete"] and not meta["complete"]
    assert meta["next_page"] is None and meta["listing_date"] is None
    row, = data["results"]
    assert row["weekly_rent_nzd"] == 500 and row["shortened"] and row["url"].endswith("/2/16-example-road")
    assert row["bedrooms"] == 2 and row["bathrooms"] == 1 and row["garages"] is None
    header, rest = PAGE.split("<article")
    card = "<article" + rest.split("</html>")[0]
    header = header.replace(" in Waikato - Page 2", "").replace("16 - 16", "1 - 15")
    first = header + "".join(card.replace("16-example", f"{i}-example") for i in range(15)) + "</html>"
    assert check(first, args=[])["meta"]["next_page"] == 2
    short = first.replace("1 - 15 of 16", "1 - 15 of 24").replace(
        "Residential Houses and Properties for Rent", "Residential Houses and Properties for Rent in Central NI")
    short = short[:short.rindex("<article")].rstrip()
    short = short[:short.rindex("<article")] + "</html>"
    partial = check(short, args=["--region", "central-ni"])["meta"]
    assert partial["returned"] == 13 and partial["total"] == 24 and partial["next_page"] == 2
    assert partial["partial"] and partial["warnings"] and not partial["complete"]
    duplicate = check(header + card * 15 + "</html>", args=[])["meta"]
    assert duplicate["partial"] and len(duplicate["skipped"]) == 14
    broken = check(first.replace("Per Week", "Per Month", 1), args=[])["meta"]
    assert broken["returned"] == 14 and broken["partial"] and len(broken["skipped"]) == 1
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    check(missing, 2)
    check(missing, 6, [])
    check(header + "</html>", 6, [])
    for a, b in (("Per Week", "Per Month"), ("Bedrooms", "Rooms"), ("$500", "$0"),
                 ("16 - 16", "1 - 1"), ("Waikato", "Otago"), ("</html>", ""), ("address", "div"),
                 ("</article>", ""), ("Page 2", "Page 1"), ("Bathrooms", "Bedrooms")):
        check(PAGE.replace(a, b), 6)
    check_fallback()
    check_macron()
    check(PAGE.replace("16-example-road", "&#x2e;&#x2e;/outside"), 6)
    check("", 6)
    check("<html>No properties</html>", 6)
    check(PAGE, 2, ["--region", "unknown"])
    check(PAGE, 2, ["--page", "0"])
    check(cli.nzfetch.Blocked("blocked"), 4)
    check(cli.nzfetch.FetchError("unavailable"), 5)
    assert check(cli.nzfetch.RateLimited("HTTP 429", retry_after="60"), 4)["retry_after"] == "60"


def check_fallback():
    alert = ('<p class="alert alert-warning">Sorry. There are no properties found in '
             'Nelson &amp; Tasman. Showing results for Rent.</p>')
    page = PAGE.replace("Waikato", "Nelson &amp; Tasman").replace("Showing 16", alert + "Showing 16")
    args = ["--region", "nelson-&-tasman", "--page", "2"]
    doc = check(page, 0, args)
    assert doc["results"] == [] and doc["meta"]["total"] == 0
    assert "National fallback results excluded" in doc["meta"]["note"]
    for bad in (page.replace(alert, f"<!--{alert}-->"), page.replace(alert, f"<div hidden>{alert}</div>"),
                page.replace(alert, alert + "<p>Unable to load listings.</p>"), page.replace(alert, alert + "</tr>")):
        check(bad, 6, args)
    check(PAGE.replace("</html>", "<a class='next' href='?page=3'>&gt;</a></html>"), 6)
    check(page.replace("found in Nelson", "found in Other"), 6, args)
    check(page.replace("Sorry.", "Warning."), 6, args)


def check_macron():
    page = PAGE.replace("16-example-road", "manawat&#x16B;-whanganui-region")
    assert check(page)["results"][0]["url"].endswith("manawat%C5%AB-whanganui-region")


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("weekly rents, listing attributes, regions, paging and failures")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
