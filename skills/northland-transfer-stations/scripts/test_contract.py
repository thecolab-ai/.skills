#!/usr/bin/env python3
"""Offline checks for directory consistency, spatial filters and opening hours."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(pages, expected, *args):
    with patch.object(cli, "fetch", side_effect=pages) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        assert fetch.call_count == len(pages)
        return data


def checks():
    listing, page = fixture()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        directory = (listing.encode(), "text/html", cli.URL + "/")
        fetch.side_effect = [directory, (page.encode(), "text/html", cli.URL + "/different")]
        assert cli.lookup(["hours", "sample-2"])["error"]["code"] == 6
        fetch.side_effect = [directory, (page.encode(), "text/html", cli.URL + "/sample-2")]
        assert cli.lookup(["hours", "sample-2"])["results"]
    hours = ("hours", "sample-2")
    check([], 2, "hours", "../unsafe")
    check([], 2, "stations", " ")
    check([], 2, "stations", "--bbox", "174,-34,175,-35")
    check([listing], 2, "stations", "missing")
    check([listing], 2, "stations", "--bbox", "171,-37,173,-34")
    check([listing], 2, "hours", "missing")
    row, = check([listing], 0, "stations", "mania")["results"]
    assert row["name"] == "Mānia Transfer Station"
    geo = check([listing], 0, "stations", "ROAD", "--bbox", "174.1,-35.5,175,-35", "--format", "geojson")
    assert geo["type"] == "FeatureCollection" and geo["features"][0]["geometry"]["coordinates"] == [174.1, -35.5]
    record = listing[listing.index("[{") + 1:listing.index("}]") + 1]
    extra = record.replace("sample-2", "other").replace("Mānia", "Other")
    card = '<a href="/help-and-contact/transferstations/other">Other Transfer Station</a>'
    for invalid in ("null", extra.replace("link", "missing"), extra.replace("Other Transfer", "O�her Transfer")):
        partial = listing.replace(record, invalid + "," + record).replace("</html>", card + "</html>")
        result = check([partial], 0, "stations")
        assert result["meta"]["skipped_stations"] == ["other"] and result["results"] == [row]
        check([partial], 6, "stations", "other")
    for broken in (extra.replace("-35.5", "null"), extra.replace("latitude", "x"),
                   extra.replace("174.1", "&quot;bad&quot;"), extra.replace("Sample Road", ""),
                   extra.replace("Other Transfer Station", "")):
        partial = listing.replace(record, broken + "," + record).replace("</html>", card + "</html>")
        for result in (check([partial], 0, "stations", "mania"),
                       check([partial], 0, "stations", "--format", "geojson"),
                       check([partial, page], 0, *hours),
                       check([partial], 6, "stations", "other"),
                       check([partial], 6, "hours", "other")):
            info = result["meta"]
            assert info["partial"] and info["directory_total"] == 2
            assert info["skipped_count"] == 1 and info["skipped_stations"] == ["other"]
            if "error" in result:
                assert "unknown" in result["error"]["message"].lower()
            else:
                assert info["total"] == 1
        check([partial.replace("other", "different", 1)], 6, "stations")
    first = page[page.index("<table>"):page.index("</table>") + 8]
    two = page.replace(first, first + "<p>Other period</p>" + first)
    data = check([listing, two], 0, *hours)
    assert data["meta"]["latest_data"] is None and data["meta"]["warnings"]
    assert data["meta"]["directory_total"] == data["meta"]["total"] == 1
    assert data["meta"]["source_url"] == cli.URL + "/sample-2"
    assert data["results"][0]["weekly"][1]["period"] == "Other period"
    other = ('<div class="accordion-item"><h4 class="accordion-header collapsed">'
             '{}<button>Open</button></h4><div class="accordion-body">{}</div></div>')
    for heading in ("Accepted Recycling", "Donations"):
        updated = page.replace("</html>", other.format(heading, "<p>Other details</p>") + "</html>")
        row, = check([listing, updated], 0, *hours)["results"]
        assert row["weekly"][0]["entries"][0]["hours"] == "8am – 1pm"
        assert row["holidays"][0]["entries"][0]["day"] == "Christmas Day"
        assert heading in row["skipped_sections"]
    materials = ('<p>Site only</p><table><tr><td colspan="2"><strong>Recycling</strong></td></tr>'
                 '<tr><td>Clear only<br>Plastic 1</td><td>FREE</td></tr></table>'
                 '<table><tr><td><strong>General</strong></td><td>&nbsp;</td></tr>'
                 '<tr><td>Trailer</td><td>$50 per tonne</td></tr>'
                 '<tr><td></td><td>($10 minimum)</td></tr></table><p>Restrictions apply</p>')
    for heading in ("Price", "Pricing", "Accepted Recycling", "Accepted Rubbish &amp; Recycling"):
        updated = page.replace("</html>", other.format(heading, materials) + "</html>")
        result = check([listing, updated], 0, *hours)
        recycling, general = result["results"][0]["materials"]
        assert recycling["entries"] == [dict(item="Clear only / Plastic 1", detail="FREE")]
        assert recycling["category"] == "Recycling" and recycling["preamble"] == "Site only"
        assert general["entries"] == [dict(item="Trailer", detail="$50 per tonne"),
                                      dict(item=None, detail="($10 minimum)")]
        assert general["note"] == "Restrictions apply" and not result["meta"]["partial"]
        broken = updated.replace("FREE", "<del>FREE</del>")
        result = check([listing, broken], 0, *hours)
        assert result["meta"]["partial"] and result["meta"]["skipped_detail_count"] == 1
        assert result["results"][0]["materials"] == [general]
        assert "table 1" in result["results"][0]["skipped_details"][0]
    damaged = updated.replace("$50 per tonne", "").replace(
        "($10 minimum)</td></tr>", "($10 minimum)</td></tr><tr><td>Bag</td><td>$3</td></tr>")
    result = check([listing, damaged], 0, *hours)
    assert result["results"][0]["skipped_details"] == ["General / Trailer"]
    assert result["results"][0]["materials"][1]["entries"] == [dict(item="Bag", detail="$3")]
    assert check([listing, updated.replace("($10 minimum)", "")], 0, *hours)["results"][0]["materials"] == [recycling]
    # Hakaru has a standalone charge with no separate heading row.
    single = ('<table><tr><td><strong>Commercial Recycling</strong></td>'
              '<td>$10.40 per m<em><sup>3</sup></em></td></tr></table>')
    priced = page.replace("</html>", other.format("Price", single) + "</html>")
    result = check([listing, priced], 0, *hours)
    assert not result["meta"]["partial"]
    only, = result["results"][0]["materials"]
    assert only["category"] == "Commercial Recycling"
    assert only["entries"] == [dict(item="Commercial Recycling", detail="$10.40 per m³")]
    withdrawn = priced.replace("$10.40", "<del>$10.40</del>")
    assert check([listing, withdrawn], 0, *hours)["meta"]["partial"]
    hidden = updated.replace("FREE", "<span hidden>FREE</span>$3")
    result = check([listing, hidden], 0, *hours)
    assert result["meta"]["partial"] and result["results"][0]["materials"] == [general]
    russell = updated.replace("Trailer", "0.5m<sup>3<span>&nbsp;</span></sup>Loose Material:")
    table = check([listing, russell], 0, *hours)["results"][0]["materials"][1]
    assert table["entries"][0]["item"] == "0.5m³ Loose Material:"
    for source in (listing, page):
        paged = source.replace("</html>", '<a REL = "next">More</a></html>')
        if source == listing:
            check([paged], 6, "stations")
        else:
            check([listing, paged], 6, *hours)
    for value, key, day in (("8am – 1pm", "weekly", "Monday"), ("9am – 3pm", "holidays", "Boxing Day")):
        for damaged in ("", f"<del>{value}</del>", f'<span style="visibility: hidden">{value}</span>'):
            result = check([listing, page.replace(value, damaged)], 0, *hours)
            assert result["meta"]["partial"] and result["meta"]["skipped_detail_count"] == 1
            assert day in result["results"][0]["skipped_details"][0]
            assert all(r["day"] != day for r in result["results"][0][key][0]["entries"])
    shop = other.format("Second Hand Store Hours", first.replace("8am – 1pm", "CLOSED"))
    updated = page.replace("</html>", shop + "</html>")
    row, = check([listing, updated], 0, *hours)["results"]
    assert len(row["weekly"]) == 1 and row["weekly"][0]["entries"][0]["hours"] == "8am – 1pm"
    assert row["other_hours"][0]["entries"][0]["hours"] == "CLOSED"
    assert row["other_hours"][0]["section"] == "Second Hand Store Hours"
    store = updated.replace("Store Hours", "Store Opening Hours")
    row, = check([listing, store], 0, *hours)["results"]
    assert len(row["weekly"]) == 1 and row["other_hours"][0]["section"] == "Second Hand Store Opening Hours"
    assert check([listing, store.replace("Second Hand", "Second–Hand")], 0, *hours)["results"][0]["other_hours"]
    check([listing, page.replace("Opening Hours", "Second-hand Store Opening Hours")], 6, *hours)
    no_holidays = page.split('<div class="accordion-item" id="public')[0] + "</html>"
    assert check([listing, no_holidays], 0, *hours)["results"][0]["holidays"] is None
    for bad in ("", listing[:-10], listing + listing, listing.replace("latitude", "x"),
                listing.replace("174.1", "NaN"), listing.replace("sample-2", "wrong", 1),
                listing.replace("sample-2", "../outside"), listing + '<a rel="next">Next</a>'):
        check([bad], 6, "stations")
    for bad in ("", page[:-35], page.replace("Mānia", "Other", 1), page.replace("Tuesday", "Monday"),
                page.replace("<p>9am – 3pm</p>", ""), page.replace("Opening Hours", "Update"),
                page.replace("Christmas Day:", "")):
        check([listing, bad], 6, *hours)
    check([cli.nzfetch.Blocked("403")], 4, "stations")
    check([listing, cli.nzfetch.FetchError("timeout")], 5, *hours)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check([listing, limited], 4, *hours)["error"]["retry_after"] == "120"


def check_empty():
    import re
    listing, _ = fixture()
    blank = re.sub(r"\[.*?\]", "[]", listing)
    empty = re.sub("<a .*?</a>", "", blank)
    check([blank], 6, "stations")
    check([empty], 6, "stations")
    check([empty], 6, "stations", "--format", "geojson")
    check([empty], 6, "hours", "sample-2")


if __name__ == "__main__":
    check_empty()
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["stations", "schedules", "spatial", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
