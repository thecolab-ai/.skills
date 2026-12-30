#!/usr/bin/env python3
"""Offline council list and tariff checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/fees.html").read_text(encoding="utf-8")
DATE = "<!--normalTemplateStart-->fees and charges for this service increased from 1 July 2025<!--normalTemplateEnd--></html>"


def offline(*args, page=PAGE, date=DATE, first=cli.SOURCE_URL, second=cli.OVERVIEW):
    replies = [(page.encode(), "text/html", first), (date.encode(), "text/html", second)]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), patch.object(
            cli.nztime, "now", return_value=datetime(2026, 1, 1)):
        return cli.lookup([*args, "--json"])


def fixtures():
    response = offline("--place", "Kopu")
    meta = response["meta"]
    assert meta["service_fee_change"] == "2025-07-01" and meta["annual_valid_from_purchase"] == "10 months"
    assert meta["total"] == 6 and meta["returned"] == 1
    assert response["results"] == [{"area": "Thames", "ramp": "Test Kōpū Ramp"}]
    assert meta["fees"]["Day pass options"]["Launch only"] == "$11"
    assert meta["fees"]["Annual permit options"]["Combo launch & park"] == "$111"
    assert offline("--place", "Mercury Bay")["meta"]["returned"] == 2
    page = PAGE.replace("Kōpū Ramp", "Kōpū Boat Ramp").replace("Test Four", "Beach Road")
    page = page.replace("</ul>", "</ul><p>Use the licence plate of your launching vehicle <em>(not your trailer).</em></p>")
    date = DATE.replace("fees and", "Test day passes or annual boat ramp permits that apply across "
                        "all Council's paying boat ramps. fees and")
    for query, label in (("Kopu ramp", "Test Kōpū Boat Ramp"), ("Test A ramp", "Test A/B Ramp"),
                         ("Beach Rd.", "Beach Road Ramp"), ("Beach Rd boat ramp", "Beach Road Ramp")):
        result = offline("--place", query, page=page, date=date)
        assert [r["ramp"] for r in result["results"]] == [label]
        assert "launching vehicle" in result["meta"]["permit_plate"] and "all paid" in result["meta"]["pass_coverage"]
    assert "permit_plate" not in meta and "pass_coverage" not in meta
    struck = PAGE.replace("Test Two Ramp", "<s>Test Two Ramp</s>")
    assert offline("--place", "Two", page=struck)["error"]["code"] == 6
    for name in ("Test One Ramp", "Unclear"):
        broken = PAGE.replace("Test Two Ramp", name)
        m = offline(page=broken)["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["skipped"] == ["Mercury Bay #2 " + name]
        assert m["returned"] == 5 and m["total"] == 6
        missed = offline("--place", "Two", page=broken)
        assert missed["error"]["code"] == 6 and missed["meta"]["skipped"] == m["skipped"]
    for price in ("", "TBC", "<del>$22</del>"):
        m = offline(page=PAGE.replace("$22", price))["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["skipped"] == ["Day pass options / Combo launch & park"]
        assert m["fees"]["Day pass options"] == {"Launch only": "$11"} and m["returned"] == 6
    broken = PAGE.replace("designated boat trailer parking areas", "unknown", 1)
    m = offline(page=broken)["meta"]
    assert m["skipped"] == ["Annual permit options / Combo launch & park"]
    assert m["fees"]["Annual permit options"] == {"Launch only": "$88"}
    with patch.object(cli, "lookup", return_value=offline(page=broken)), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped 1 Annual permit options / Combo" in out.getvalue() and "$111" not in out.getvalue()


def hostile():
    assert offline("--page", "2")["error"]["code"] == 2
    for place in ["", "\u0304", "Unknown"]:
        assert offline("--place", place)["error"]["code"] == 2
    next_page = "<link rel = 'next' href='?page=2'>"
    assert offline(page=next_page + PAGE)["error"]["code"] == 6
    assert offline(date=next_page + DATE)["error"]["code"] == 6
    for bad in (PAGE[:-10], PAGE.replace("</table>", "", 1), PAGE.replace("<td>Fee", "<td>Cost"),
                PAGE.replace("Thames", "Changed"), PAGE.replace(" Ramp", " unknown"),
                PAGE.replace("$22", "").replace("$11", ""), PAGE.replace("Day pass options", "load more"), "blocked"):
        result = offline(page=bad)
        assert not result["results"] and result["error"]["code"] == 6
    assert offline(date=DATE.replace("2025", "2030"))["error"]["code"] == 6
    assert offline(first=cli.OVERVIEW)["error"]["code"] == 6
    assert offline(second=cli.SOURCE_URL)["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.UnexpectedReply("HTTP 404"), 6), (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[(PAGE.encode(), "text/html", cli.SOURCE_URL), exc]):
            result = cli.lookup([])
            assert result["error"]["code"] == code and not result["results"]
            assert result["meta"]["source_url"] == cli.OVERVIEW
    for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            result = cli.lookup([])
            assert result["error"]["code"] == code and not result["results"]
            assert result["error"].get("retry_after") == exc.retry_after


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
