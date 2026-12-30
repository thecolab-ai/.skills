#!/usr/bin/env python3
"""Offline trip page and source failures."""
from datetime import datetime
import json
from unittest.mock import patch

from smoke_test import ROOT, PAGES, cli, fixtures, run
from contract_test import audit_skill


def check_names_and_ice():
    import io
    from contextlib import redirect_stdout
    for key, names in {
        "landing": ["Glacier Encounter", "Glacier Landing", "Encounter"],
        "hike": ["Glacier Hēli–Hike", "Heli Hike", "HIKE"],
        "adventure": ["Glacier Adventure", "Franz Josef Glacier Adventure"],
        "climb": ["“Heli Ice Climb”", "Ice Climb", "Glacier Heli Ice Climb"],
    }.items():
        for name in names:
            data = run(name, page=PAGES[key])
            assert data["results"][0]["tour"] == cli.TOURS[key][1]
    for name in (" ’ ", "Heli Hike from Queenstown"):
        run(name, 2)

    field = '<h4 class="itinerary-subtitle">{}</h4><p class="itinerary-text">{}</p>'
    ice = field.format("Ice Time", "Up to 5.5 hours spent on ice")
    food = field.format("Food", "Lunch and drinks included")
    faq = '<div class="faq__a"><p>Expect to be on the ice for two and a half hours, with stops.</p></div>'
    page = PAGES["adventure"].replace("</body>", ice + food + faq + "</body>")
    row, = run("adventure", page=page)["results"]
    assert row["itinerary_ice_time"].startswith("Up to 5.5") and row["faq_ice_time"] == "two and a half hours"
    assert "estimates may differ" in row["warning"] and row["food"] == "Lunch and drinks included"
    assert "8 hours" in row["duration"]
    with patch.object(cli, "fetch_text", side_effect=[page, PAGES["terms"]]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["adventure"]) == 0
    for value in (row["itinerary_ice_time"], row["faq_ice_time"], row["food"]):
        assert value in out.getvalue()
    for change in ("", faq + faq):
        row, = run("adventure", page=page.replace(faq, change))["results"]
        assert row["itinerary_ice_time"] is row["faq_ice_time"] is None
        assert "Could not verify both" in row["warning"]
    hike = PAGES["hike"].replace("</body>", ice + faq.replace("two and a half", "up to 2") + "</body>")
    assert run("hike", page=hike)["results"][0]["faq_ice_time"] == "up to 2 hours"
    landing = PAGES["landing"].replace("</body>", field.format("Ice Time", "Spend 15 minutes on the glacier") + "</body>")
    row, = run("landing", page=landing)["results"]
    assert "15 minutes" in row["itinerary_ice_time"] and row["food"] is row["faq_ice_time"] is None


def check_boundaries():
    page = PAGES["hike"]
    for link in (cli.BASE + "glacier-heli-hike/?page=2", "/tours/page/2/"):
        run("hike", 6, page.replace("</html>", f'<a href="{link}">2</a></html>'))
    run("hike", 6, page.replace("<body>", "<body><h2>Service temporarily unavailable</h2>"))
    ice = '<h4 class="itinerary-subtitle">Ice Time</h4><p class="itinerary-text">Up to 2.5 hours</p>'
    faq = '<div class="faq__a"><p>Expect to be on the ice for {}</p></div>'
    for broken in ("a while.</p></div><div class=\"faq__a\"><p>Check in 2 hours ahead.",
                   "two hours and thirty minutes.", "2 hours to 3 hours."):
        row, = run("hike", page=page.replace("</body>", ice + faq.format(broken) + "</body>"))["results"]
        assert row["itinerary_ice_time"] is row["faq_ice_time"] is None
        assert row["price_nzd"] == 899


def check_redirects():
    from smoke_test import invoke
    trip = cli.BASE + cli.TOURS["hike"][0]
    page = (PAGES["hike"].encode(), "text/html", trip)
    for final, code in ((cli.TERMS.rstrip("/"), 0), (trip, 6)):
        terms = (PAGES["terms"].encode(), "text/html", final)
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[page, terms]):
            assert invoke("hike")[0] == code


if __name__ == "__main__":
    check_boundaries()
    check_names_and_ice()
    check_redirects()
    report = audit_skill(ROOT)
    fixtures()
    run("private", 2)
    run("hike", now=datetime(2027, 9, 30))
    assert "Expired fare" in run("hike", now=datetime(2027, 10, 1))["results"][0]["warning"]
    run("hike", 6, PAGES["hike"].replace('</html>', '<a href="/more" rel = "nofollow next">Next</a></html>'))
    run("hike", 6, PAGES["hike"].replace('</html>', '<a href="?page=2">2</a></html>'))
    for page in ("", PAGES["climb"], PAGES["hike"][:-12], PAGES["hike"] + '<a rel="next">'):
        run("hike", 6, page)
    for name, old, new in (("hike", "Adult or Child", "Adult"), ("hike", "$899", "$8,99"),
                           ("hike", "7:15am", "7:12am"), ("hike", "10:00am trip", "11:00am trip"),
                           ("hike", "Summer", "Winter"), ("hike", "hours in advance", ""),
                           ("landing", "4 years.", "6 years."), ("landing", "Daily departures", ""),
                           ("adventure", "and maximum occupancy", ""), ("adventure", "December - March", ""),
                           ("climb", "year round on demand", ""), ("climb", "7:15am briefing", "7:10am briefing"),
                           ("climb", "7.05am", "8.00am"), ("climb", "Are over the age", "")):
        assert old in PAGES[name]
        run(name, 6, PAGES[name].replace(old, new))
    for fragment in ("NZD", "paying parent", "</html>"):
        run("hike", 6, terms=PAGES["terms"].replace(fragment, ""))
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        data = run("landing", code, terms=exc)
        assert data["error"].get("retry_after") == exc.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
