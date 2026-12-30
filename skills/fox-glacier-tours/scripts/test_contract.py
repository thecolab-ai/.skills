#!/usr/bin/env python3
"""Test sitemap damage, dated prices and minimums offline."""
import json
from unittest import TestCase
from unittest.mock import patch
import cli
from smoke_test import INDEX, NOW, ROOT, TOUR, fixtures
from contract_test import audit_skill


def query(*args, listing=INDEX, page=TOUR, code=0):
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, \
            patch.object(cli, "fetch", side_effect=[listing, page]):
        clock.now.return_value = NOW
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith("https://")
    if code:
        assert data["results"] == []
    return data


def check():
    fixtures()
    slug = "flying-fox-heli-hike"
    assert query()["meta"]["total"] == 2
    assert query(slug)["results"][0]["price_valid_to"] == "2027-09-30"
    historical = (TOUR.replace(slug, "mt-fox-day-hike").replace("Flying Fox Heli Hike", "Mt Fox Day Hike")
                  .replace("Up to 5 hours", "8- 9 Hours").replace("Check-in 20", "Check in -20")
                  .replace("September 2027", "September 2024"))
    old = query("mt-fox-day-hike", page=historical)
    assert "Expired" in old["meta"]["scope"] and "Check in -20" in old["results"][0]["times_and_check_in"]
    query("mt-fox-day-hike", page=historical.replace("8- 9", "9- 8"), code=6)
    nested = TOUR.replace("<p>Trips require 4 people.</p>",
                          "<div>Trips require 4 people.</div><p>Weekend trips require 6 people.</p>")
    assert query(slug, page=nested)["results"][0]["minimum_numbers"] == (
        "Trips require 4 people. Weekend trips require 6 people.")
    for invalid in ("", "unknown", "../foo", "--page"):
        query(invalid, code=2)
    for xml in ("", INDEX[:-12], INDEX.replace("urlset", "sitemapindex")):
        query(listing=xml, code=6)
    for old in ("mt-fox-day-hike", "2025-03-10"):
        m = query(listing=INDEX.replace(old, "?"))["meta"]
        assert m["partial"] and m["skipped_count"] == 1
    for old, new in (("Tour Times", "Different"), ("11:50am", "11:80am"),
                     ("$700", "<del>$700</del>"), ("$650", "$6,50"),
                     ("$700", "<template>$700</template>"), ("$700", "<script>$700</script>"), ("$2,500", "$"),
                     ("4 people", "?"), ("10 years", ""), ("flying-fox", "some-other"),
                     ("per adult", "per day"), ("</html>", ""), ("2026", "2099")):
        assert old in TOUR
        query(slug, page=TOUR.replace(old, new), code=6)
    # The expiry date has ended in New Zealand before the UTC date changes.
    assert "Expired" in query(slug, page=TOUR.replace("30 September 2027", "23 December 2026"))["meta"]["scope"]
    query(listing=cli.nzfetch.Blocked("403"), code=4)
    query(slug, page=cli.nzfetch.FetchError("timeout"), code=5)
    limited = query(slug, page=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
    assert limited["error"]["retry_after"] == "30"


def check_names_and_inclusions():
    section = ('<h2>What we provide</h2><p>⊕ Boots &amp; socks</p><p>⊕ A jacket</p>'
               '<h2>What to bring</h2><p>⊕ Snacks</p>')
    page = TOUR.replace("</body>", section + "</body>")
    for name in ("  “Flying Fōx” Heli–Hike ", "Flying Fox", "heli hike"):
        row, = query(name, page=page)["results"]
        assert row["slug"] == "flying-fox-heli-hike"
        assert row["what_we_provide"] == ["Boots & socks", "A jacket"]
    assert query("flying fox")["results"][0]["what_we_provide"] is None
    changed = page.replace("Flying Fox Heli Hike", "Flying Fōx Heli–Hike")
    assert query("Flying Fox", page=changed)["results"][0]["name"] == "Flying Fōx Heli–Hike"
    # Older titles can use an apostrophe where the URL has a word separator.
    original = "flying-fox-heli-hike"
    legacy = "fox-s-heli-hike"
    changed = TOUR.replace(original, legacy).replace("Flying Fox Heli Hike", "Fox’s Heli Hike")
    assert query(legacy, listing=INDEX.replace(original, legacy), page=changed)["results"][0]["slug"] == legacy
    for hidden in ("<!--" + section + "-->", '<p aria-hidden="true">⊕ A jacket</p>',
                   '<div hidden>' + section + '</div>'):
        fragment = section.replace("<p>⊕ A jacket</p>", hidden) if hidden.startswith("<p") else hidden
        data = query("Flying Fox", page=page.replace(section, fragment))
        assert data["results"][0]["what_we_provide"] is None
        assert data["results"][0]["price_valid_to"] == "2027-09-30"
    for bad in ("<del>⊕ A jacket</del>", "changed", "⊕ A jacket</p>except in summer<p>"):
        data = query("Flying Fox", page=page.replace("⊕ A jacket", bad))
        assert data["results"][0]["what_we_provide"] is None
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert "inclusions" in data["meta"]["skipped"][0]
    message = query("Fox", code=2)["error"]["message"]
    assert "mt-fox-day-hike" in message and "flying-fox-heli-hike" in message
    query("fly", code=2)
    query("Flying Fox", listing=INDEX.replace("mt-fox-day-hike", "?"), code=6)
    repeated = INDEX.replace("</urlset>", INDEX[INDEX.index("<url>"):INDEX.index("</url>")+6] + "</urlset>")
    partial = query(listing=repeated)["meta"]
    assert partial["skipped_count"] == 2 and all("mt-fox-day-hike" in s for s in partial["skipped"])


def check_redirects():
    url = cli.PREFIX + "flying-fox-heli-hike/"
    body = TOUR
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", url.removesuffix("/"))):
        assert cli.fetch(url) == body
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", cli.INDEX)):
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch(url)


if __name__ == "__main__":
    check_redirects()
    check_names_and_inclusions()
    import cli
    from nztime import NZ
    assert cli.NZ is NZ
    check()
    result = audit_skill(ROOT)
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
