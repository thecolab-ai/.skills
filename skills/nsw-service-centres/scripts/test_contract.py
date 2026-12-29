#!/usr/bin/env python3
"""Offline location matching and daily opening hours checks."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOW, SEARCH, PAGE, check_fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(term="Newcastle", data=SEARCH, page=PAGE, expected=0, redirect=lambda url: url):
    def fetch(url, **kwargs):
        search = url.startswith(cli.SEARCH)
        reply = data if search else page
        if isinstance(reply, Exception):
            raise reply
        if search:
            return json.dumps(reply).encode(), "application/json", redirect(url)
        return reply.encode(), "text/html", redirect(url)

    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=fetch
    ) as request, redirect_stdout(io.StringIO()) as out:
        code = cli.main([term, "--json"])
    payload = json.loads(out.getvalue())
    assert code == expected, payload
    meta = payload["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith(cli.BASE)
    if expected:
        assert payload["error"]["code"] == expected and not payload["results"]
        if expected == 2:
            assert request.call_count <= 1
    return payload


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    for query in ("Newcāstle", "Newca\u0304stle"):
        assert invoke(query)["results"][0]["name"] == "Newcastle Service Centre"
    unrelated = deepcopy(SEARCH)
    unrelated["links"]["self"]["href"] = cli.search_url("Newtown")
    invoke("Newtōwn", data=unrelated, expected=6)
    data = deepcopy(SEARCH)
    data["data"][0]["attributes"]["field_store_status_text"] = "Example notice"
    quiet = PAGE.replace("</li>", "</li><li>Quiet Hour 10am to 11am</li>", 1)
    data["links"]["self"]["href"] = data["links"]["self"]["href"].replace("Newcastle", "newcastle")
    result = invoke("newcastle", data=data, page=quiet)
    assert result["meta"]["days"] == 12 and result["meta"]["paging_complete"]
    row = result["results"][0]
    assert row["location_note"] == "Example notice" and len(row["notices"]) == 1
    # Menindee, Wanaaring and Lord Howe publish this outside notice divs.
    caveat = "Days and times are indicative only."
    alert = next(line for line in PAGE.splitlines() if line.startswith('<div class="notice '))
    for replacement, expected in [(f"<p>{caveat}</p>", [caveat]),
                                  (alert + f"<p>{caveat}</p>", row["notices"] + [caveat])]:
        remote = invoke(page=PAGE.replace(alert, replacement))
        assert remote["results"][0]["notices"] == expected
    assert row["hours"][0]["entries"][-1] == "Quiet Hour 10am to 11am"
    for city, zone in [("Broken Hill", "Broken_Hill"), ("Lord Howe", "Lord_Howe")]:
        title = city + " Service Centre"
        alternative = PAGE.replace("Newcastle Service Centre", title)
        assert cli.parse(alternative.strip(), title, row["url"], NOW)["timezone"] == "Australia/" + zone
    # At Sydney midnight Broken Hill is still on the previous calendar date.
    midnight = datetime.fromisoformat("2026-12-23T13:00:00+00:00")
    cached = cli.parse(quiet.strip(), row["name"], row["url"], midnight)
    assert cached["hours"] == row["hours"][1:]
    sunday = quiet[:quiet.index("<dt>")] + quiet[quiet.rindex("<dt>", 0, quiet.index("</dl>", quiet.index("<dt>"))):]
    monday = datetime.fromisoformat("2026-12-27T13:00:00+00:00")
    cached = cli.parse(sunday.strip(), row["name"], row["url"], monday)
    assert cached["hours"] == row["hours"][-7:]
    assert "Next week is unknown" in cached["notices"][-1]
    title = "Broken Hill Service Centre"
    western = quiet.replace(row["name"], title).strip()
    assert cli.parse(western, title, row["url"], midnight)["hours"] == row["hours"]
    later = datetime.fromisoformat("2026-12-23T15:04:00+00:00")
    assert cli.parse(western, title, row["url"], later)["hours"] == row["hours"][1:]
    for when, page in [("2026-12-25", PAGE), ("2026-12-24", PAGE.replace("24 December", "25 December")),
                       ("2026-12-24", PAGE.replace("3 January", "4 January"))]:
        try:
            cli.schedule(page, datetime.fromisoformat(when).date())
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted stale or incomplete cached schedule")
    data = deepcopy(SEARCH)
    data["meta"]["count"] = 2
    invoke(data=data, expected=6)
    extra = deepcopy(data["data"][0])
    extra["attributes"]["title"] = "Newcastle Example"
    data["data"].append(extra)
    result = invoke(data=data)
    assert result["meta"]["candidates"] == ["Newcastle Service Centre", "Newcastle Example"]
    assert result["results"][0]["name"] == "Newcastle Service Centre"
    data["links"]["self"]["href"] = cli.search_url("New")
    invoke("New", data=data, expected=2)
    extra["attributes"]["path"]["alias"] = None
    partial = invoke("New", data=data, expected=6)["meta"]
    assert partial["partial"] and partial["skipped_count"] == 1
    assert partial["skipped"][0]["row"] == "Newcastle Example"
    assert partial["candidates"] == ["Newcastle Service Centre"]
    data["links"]["self"]["href"] = cli.search_url("Newcastle")
    exact = invoke(data=data)
    assert exact["results"][0]["name"] == "Newcastle Service Centre"
    assert exact["meta"]["skipped"] == partial["skipped"]
    # A missing title could be a second exact match, unlike a known fragment.
    extra["attributes"]["title"] = None
    unknown = invoke(data=data, expected=6)
    assert unknown["meta"]["skipped"][0]["row"] == "Location 2"
    invoke(data=dict(SEARCH, links={**SEARCH["links"], "prev": {}}), expected=6)
    paged = deepcopy(SEARCH)
    paged["data"].extend({"attributes": dict(SEARCH["data"][0]["attributes"], title=f"Newcastle {i}")}
                         for i in range(49))
    paged["meta"]["count"] = 51
    paged["links"]["next"] = {"href": cli.search_url("Newcastle")[:-1] + "50"}
    assert not invoke(data=paged, expected=2)["meta"]["paging_complete"]
    assert cli.plain("T<strong>his</strong> <a>centre</a>\u200b.") == "This centre."
    invoke(" ", expected=2)
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    term = "Zzxqnoexistingcentre"
    canonical = empty["links"]["self"]["href"]
    result = invoke(term, data=empty, expected=2, redirect=lambda url: canonical)
    assert result["meta"]["total_matches"] == 0
    invoke(term, data=empty, expected=6, redirect=lambda url: url.replace("store?", "store/?"))
    invoke(term, data=empty, expected=6, redirect=lambda url: cli.SEARCH)
    invoke(term, data=empty, expected=6, redirect=lambda url: url.replace(term, "Other"))
    invoke(term, data=dict(empty, links={}), expected=6)
    invoke(term, data=dict(empty, links=SEARCH["links"]), expected=6)
    invoke(term, data=dict(empty, message="Unavailable"), expected=6)
    invoke(expected=6, redirect=lambda url: url.replace("newcastle-service-centre", "other"))

    invoke("wrong", expected=6)
    invoke(data={**SEARCH, "links": {**SEARCH["links"], "next": {}}}, expected=6)
    for old, new in [("23 December", "22 December"), ("Wednesday", "Thursday"),
                     ("</dd>", ""), ("__times", "__changed"), ("notice--info", 'notice--info"><div'),
                     ('id="page-title"', 'id="other"'), ('rel="canonical"', 'rel="other"'),
                     ("2026-12-08", "2030-12-08"), ("opening-hours--today", "yesterday")]:
        assert old in PAGE
        invoke(page=PAGE.replace(old, new, 1), expected=6)
    bad_day = invoke(page=PAGE.replace("Open\n8:30am", "Unknown", 1))
    assert bad_day["meta"]["days"] == 11 and bad_day["meta"]["partial"]
    assert bad_day["meta"]["skipped_count"] == 1 and bad_day["meta"]["skipped"][0]["row"] == "2026-12-23"
    assert bad_day["results"][0]["hours"][0]["date"] == "2026-12-24"
    struck = invoke(page=PAGE.replace("8:30am to 5pm", "<del>8:30am to 5pm</del>", 1))
    assert struck["meta"]["skipped"][0]["row"] == "2026-12-23"
    assert cli.search_name("St–Māry’s") == "St Marys"
    assert invoke("‘Newcāstle–Service Centre’", data=dict(
        SEARCH, links={"self": {"href": cli.search_url("Newcastle Service Centre")}}))["results"]
    intro = "<h3>View all services</h3><ul><li>Website</li></ul><h3>Services available at this location</h3>"
    details = ('<section class="page-section"><h2>Services</h2>' + intro +
               '<ul><li><a href="/">Driver testing</a></li></ul></section>'
               '<section class="page-section"><h3>Payment methods</h3><ul><li>Cash</li></ul></section>'
               '<section class="page-section"><h2>Accessibility facilities</h2>'
               '<ul class="facilities"><li class="loop">Hearing loop</li></ul></section>')
    for section in (details, details.replace(intro, "")):
        row = invoke(page=PAGE.replace("</html>", section + "</html>"))["results"][0]
        assert row["services"] == ["Driver testing"] and row["payment_methods"] == ["Cash"]
        assert row["accessibility_facilities"] == ["Hearing loop"]
    withdrawn = details.replace("<li>Cash</li>", "<li><del>Cash</del></li><li>EFTPOS</li>")
    assert cli.visit_details(withdrawn)["payment_methods"] == ["EFTPOS"]
    limited = '<section class="page-section"><h2>Services</h2><p>Residents only.</p></section>'
    assert invoke(page=PAGE.replace("</html>", limited + "</html>"))["results"][0]["service_notes"] == ["Residents only."]
    invoke(page="", expected=6)
    invoke(page=PAGE[:-30], expected=6)
    invoke(data=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(page=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(page=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


if __name__ == "__main__":
    raise SystemExit(main())
