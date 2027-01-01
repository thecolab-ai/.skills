#!/usr/bin/env python3
"""Offline pass checks and malformed response cases."""
import re
import json

from smoke_test import ROOT, cli, fixtures, run, sample
from contract_test import audit_skill


if __name__ == "__main__":
    result = audit_skill(ROOT)
    fixtures()
    run("ticket", [], 2)
    for kind in cli.PAGES:
        index, page, exclusions = sample(kind)
        discounts = ("<h3>Discounts</h3><p>Provide proof of membership before purchase.</p>"
                     '<p><a href="/parks-and-recreation/places-to-stay/discounts-for-organisations/">'
                     "Organisations entitled to discounts</a></p>")
        extra = page.replace("<h2>", discounts + "<h2>", 1)
        row = run(kind, [index, extra, exclusions], 0)["results"][0]
        assert row["discounts_url"] == cli.BASE + "discounts-for-organisations/"
        assert any("proof of membership" in rule for rule in row["conditions"])
        damaged = run(kind, [index, page.replace("Free", ""), exclusions], 0)
        assert run(kind, [index, page.replace("Free", ""), exclusions], 0,
                   args=["--find", "unknown"])["results"][0]["exclusions"]["matches"] == []
        assert len(damaged["results"][0]["prices_nzd"]) == 2
        assert damaged["meta"]["skipped"] == 1 and "Infant" in damaged["meta"]["skipped_records"][0]
        run(kind, [index, re.sub(r"\$[0-9.]+|Free", "?", page), exclusions], 6)
        broken = exclusions.replace("inclusive", "", 1)
        partial = run(kind, [index, page, broken], 0)
        assert partial["meta"]["skipped"] == 1 and partial["meta"]["partial"]
        assert ("Trounson" if kind == "campsite" else "Tongariro") in partial["meta"]["skipped_records"][0]
        run(kind, [index, page, broken], 6, args=["--find", "unknown"])
        for i in range(3):
            pages = sample(kind)
            pages[i] = ""
            run(kind, pages, 6)
        old = run(kind, [index.replace("2026", "2024"), page, exclusions], 0)
        assert old["meta"]["warning"].count("over a year old") == 2
        for bad in (index.replace("2026", "2030"),
                    index.replace("lastmod", "date")):
            run(kind, [bad], 6)
        for bad in (page[:-12], page.replace("Adult", "Youth"),
                    page.replace("cannot be modified", ""), page.replace("48 hours", ""),
                    page.replace("identification", ""), page.replace("</html>", '<a REL = next href="?page=2">More</a></html>'),
                    page + '<a rel="next">'):
            run(kind, [index, bad, exclusions], 6)
        for bad in (exclusions[:-18], exclusions.replace("Northland", ""),
                    re.sub(r"(Northland</(?:h3|p)>)", r"\1Another excluded site", exclusions, count=1),
                    exclusions.replace("</li>", "</li>Another excluded site", 1),
                    exclusions.replace("maintenance", ""),
                    exclusions + '<a rel="next">'):
            run(kind, [index, page, bad], 6)
        for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                          (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            data = run(kind, [index, page, exc], code)
            assert data["error"].get("retry_after") == exc.retry_after
    index, page, exclusions = sample("campsite")
    for invalid in ("32 December", "31 April", "2 Unknown"):
        broken = exclusions.replace("26 December", invalid, 1)
        partial = run("campsite", [index, page, broken], 0)
        assert partial["results"][0]["exclusions"]["listed_entries"] == 24
        assert "Trounson" in partial["meta"]["skipped_records"][0]
        run("campsite", [index, page, broken], 6, args=["--find", "Trounson"])
    for marker in ("valid for one year from", "Email confirmation of your booking"):
        changed = page.replace(marker, "changed wording")
        partial = run("campsite", [index, changed, exclusions], 0)
        assert partial["meta"]["partial"] and marker in partial["meta"]["warning"]
        assert len(partial["results"][0]["prices_nzd"]) == 3
    camp = run("Campsite", [index, page, exclusions], 0, args=["--find", "‘Totaranui’"])["results"][0]
    assert camp["exclusions"]["matches"] == [dict(section="Individual campsite exclusions", region="Nelson/Tasman",
        entry="Tōtaranui Campground excluded 26 December to 8 February inclusive")]
    assert camp["exclusions"]["listed_entries"] == 25
    assert any("valid for one year from" in r for r in camp["conditions"])
    assert any(r.startswith("For bookable campsites") and "Email confirmation" in r for r in camp["conditions"])
    hut_index, hut_page, hut_exclusions = sample("hut")
    for invalid in ("31 November to 30 April", "1 November to 30 February"):
        changed = hut_exclusions.replace("1 November to 30 April", invalid)
        run("hut", [hut_index, hut_page, changed], 6, args=["--find", "Routeburn"])
    blank = hut_exclusions.replace("Lane Cove Hut", "")
    kept = run("hut", [hut_index, hut_page, blank], 0, args=["--find", "Cape Brett"])
    assert kept["meta"]["skipped_records"] == ["Northland item 2 (blank)"]
    assert kept["results"][0]["exclusions"]["matches"][0]["entry"] == "Cape Brett Hut"
    huts = run("hut", sample("hut"), 0, args=["--find", "Canterbury—Aoraki"])["results"][0]
    assert len(huts["exclusions"]["matches"]) == 7
    miss = run("hut", sample("hut"), 0, args=["--find", "unknown"])
    assert not miss["results"][0]["exclusions"]["matches"] and "rules can still apply" in miss["meta"]["warning"]
    run("hut", [], 2, args=["--find", " ’ "])
    empty = re.sub(r"(<h3>Northland</h3>\s*<ul>).*?</ul>", r"\1</ul>", exclusions, flags=re.S)
    run("campsite", [index, page, empty], 6, args=["--find", "Northland"])
    mixed = run("campsite", [index, page, empty], 0)
    assert mixed["meta"]["partial"] and "Northland" in mixed["meta"]["warning"]
    groups = mixed["results"][0]["exclusions"]["sections"]["Individual campsite exclusions"]
    assert groups[0] == {"region": "Northland", "entries": []} and groups[1]["entries"]
    run("campsite", sample("campsite"), 0, redirect=lambda url: url.rstrip("/"))
    run("campsite", sample("campsite"), 6, redirect=lambda url: url.replace("-exclusions/", "/"))
    run("campsite", [index, page, empty.replace("<ul></ul>", "<ul>Unavailable</ul>")], 6)
    for term in ("$3", "$10", "Age group", "30-day period", "not made a booking",
                 "For bookable campsites", "For non-bookable/self-registration campsites"):
        run("campsite", [index, page.replace(term, ""), exclusions], 6)
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
