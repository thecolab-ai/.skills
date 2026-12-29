#!/usr/bin/env python3
"""Check price qualifiers, directory parsing and failures."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures


def run(code, page=SAMPLE, location="Example", error=None, final=cli.URL):
    args = ["--json"] if location is None else ["--location", location, "--json"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final),
                      side_effect=error):
        data = cli.read(args)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not data["results"]
    return data


def check():
    fixtures()
    m = run(0)["meta"]
    assert m["locations_returned"] == m["locations_total"] == 2 and m["paging_complete"]
    assert m["currency"] == "NZD" and m["effective_date"] is None and m["total"] == 3
    assert run(0, location="Kowhai–Station")["meta"]["locations_returned"] == 1
    assert run(0, location="KOWHAI")["meta"]["locations"][0]["mode"] == "drive-in"
    assert "locations" not in run(0, location=None)["meta"]
    for query in ("Hawke’s Bay", "Hawkes Bay", "Hawke's Bay"):
        assert run(0, SAMPLE.replace("Kōwhai Station", "Hawke's Bay"), query)["meta"]["locations_returned"] == 1
    run(2, location="’")
    run(2, location=" ")
    run(2, location="missing")
    run(6, "")
    run(6, final=cli.URL + "archive")
    run(6, SAMPLE + "<link REL = 'alternate Next'>")
    for link in ("<link rel=next href=/more>", "<a rel='ne&#120;t' href='/more'>More</a>"):
        run(6, SAMPLE.replace("</html>", link + "</html>"))
    for old in ("</html>", "$11", "AA Member", "unless otherwise stated", "only available",
                "discounts may not apply", 'id="book"', "drive-in", "h4-style", "<li>", "</table>"):
        assert old in SAMPLE
        run(6, SAMPLE.replace(old, "", 1))
    for old, category in (("Motorcycles", "Motorcycles"), ("$15", "Motorcycles"),
                          ("cars*", "Light vehicles"), ("Prices vary", "Light trailers")):
        partial = run(0, SAMPLE.replace(old, "", 1), location=None)
        assert partial["meta"]["skipped"] == [category] and partial["meta"]["skipped_count"] == 1
        assert partial["meta"]["returned"] == 2 and partial["meta"]["total"] == 3
        for rate in partial["results"]:
            assert not rate["vehicle"].startswith(category)
            assert ("premium_note" in rate) == rate["vehicle"].startswith("Light vehicles")
    run(6, SAMPLE.replace("$15", "").replace("$12", "").replace("Prices vary", ""))
    mt = SAMPLE.replace("Kōwhai Station", "Mt Kōwhai")
    assert run(0, mt, "Mount")["meta"]["locations"][0]["branch"] == "Mt Kōwhai"
    assert run(0, mt, "Mt.")["meta"]["locations"][0]["branch"] == "Mt Kōwhai"
    assert run(0, mt, "Mount–Kowhai")["meta"]["locations"][0]["branch"] == "Mt Kōwhai"
    for broken in ("", "Kōwhai &#65533;", "<s>Kōwhai Station</s>"):
        page = SAMPLE.replace("Kōwhai Station", broken)
        m = run(0, page)["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and "drive-in Example #1" in m["warning"]
        assert m["locations_total"] == 2 and m["locations_returned"] == 1
        run(6, page, "Kowhai")
    duplicate = SAMPLE.replace("</li>", '</li><li><a href="/maps/?location=example-station">Other</a></li>', 1)
    m = run(0, duplicate)["meta"]
    assert "Other" in m["warning"] and "Kōwhai Station" in m["warning"]
    assert [r["url"] for r in m["locations"]][:2] == [None, None]
    answer = ("<span>What happens if my vehicle fails its WoF? </span>"
              "<p>Example can be reinspected by the <b>same tester within 10 days.</b></p>"
              "<p>Then a fee applies.</p><h4>Next question</h4><p>Unrelated</p>")
    page = SAMPLE.replace("</html>", answer + "</html>")
    assert run(0, page, None)["meta"]["reinspection_note"] == (
        "Example can be reinspected by the same tester within 10 days. Then a fee applies.")
    assert run(0, page.replace("Then a fee applies.", ""))["meta"]["reinspection_note"] is None
    for bad in (page.replace("Then a fee applies.", "<del>Then a fee applies.</del>"),
                page.replace("same tester within 10 days.", "tester."),
                page.replace("Then a fee applies.", "Send feedback.")):
        assert run(0, bad, None)["meta"]["reinspection_note"] is None
    for old in ("<s>$12</s>", "<del>$12</del>", '<span style="display:none">$12</span>'):
        assert run(0, SAMPLE.replace("$12", old))["meta"]["skipped"] == ["Light vehicles"]
    for label in ("AA Member", "$11", "only available", "unless otherwise stated"):
        run(6, SAMPLE.replace(label, f"<del>{label}</del>"))
    run(6, SAMPLE.replace("AA Member", "temp").replace("Non-Member", "AA Member").replace("temp", "Non-Member"))
    for bad in ("https://example.invalid/", "/maps/?location=example&amp;lang=en", "", "https://["):
        page = SAMPLE.replace("https://www.aa.co.nz/maps/?location&#61;example-station", bad)
        data = run(0, page)
        assert len(data["results"]) == 3 and data["meta"]["partial"]
        assert "Kōwhai Station" in data["meta"]["warning"]
        assert run(0, page, "KOWHAI")["meta"]["locations"][0]["url"] is None
    run(6, SAMPLE.replace("</table>", "<tr><td>Fees</td></tr></table>"))
    run(6, SAMPLE + '<a rel="next">Next</a>')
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
    print("[PASS] fixture WoF rates, caveats, location links and network errors")
