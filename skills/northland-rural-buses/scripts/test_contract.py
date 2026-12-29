#!/usr/bin/env python3
"""Check reduced BusLink markup with synthetic data."""
from contextlib import redirect_stdout
import io
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/table.html").read_text(encoding="utf-8")
FAR = """<html><h1>Far North Link</h1>
<h2 class="feature-card--heading">Summer hours</h2>
<div class="feature-card--text text-block"><p>Reduced service</p></div></html>"""


def query(*pages, service="mid-north-2"):
    with patch.object(cli, "fetch", side_effect=pages):
        return cli.run([service, "--json"])


def fixtures():
    data = query(PAGE)
    url = cli.BASE + "/" + cli.ROUTES["mid-north-2"][0]
    alternate = url + "/"
    for final, expected in ((alternate, 0), (url.rstrip("/") + "/other", 6)):
        reply = (PAGE.encode(), "text/html", final)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
            result = cli.run(["mid-north-2"])
        assert result.get("error", {}).get("code", 0) == expected, result

    am, pm = data["results"]
    assert data["meta"]["total_stops"] == 5 and data["meta"]["total_runs"] == 2
    assert data["meta"]["timetable_date"] == "unknown" and data["meta"]["retrieved_at"].endswith("Z")
    assert "backwards" in am["warnings"][0] and len(am["warnings"]) == 1
    assert am["stops"][1] == dict(stop="Middle (on request)", role=None, time="10:00")
    assert "repeats" in pm["warnings"][0] and len(pm["warnings"]) == 1
    assert pm["stops"][0]["stop"] == "West" and pm["stops"][-1]["role"] == "Arrive"
    assert pm["operating_days"] == "Wednesday only" and data["meta"]["notes"] == ["Approximate"]
    route = PAGE.replace(cli.ROUTES["mid-north-2"][1], cli.ROUTES["ahipara"][1])
    extra = query(route, FAR, service="ahipara")["meta"]["far_north"]
    assert extra["source_url"] == cli.FAR and extra["notices"][0]["detail"] == "Reduced service"
    assert query(route, FAR + "<link rel=next>", service="ahipara")["error"]["code"] == 6
    paged = FAR.replace('</html>', '<a href="?page=2">Next</a></html>')
    assert query(route, paged, service="ahipara")["error"]["code"] == 6
    paged = FAR.replace('</html>', '<a href="/news?area=all&amp;page=2">Next</a></html>')
    assert query(route, paged, service="ahipara")["error"]["code"] == 6
    assert query(route, "", service="ahipara")["error"]["code"] == 6
    holiday = FAR.replace("Reduced service", "<span>Mon 21</span><sup>st</sup></p><p>Tue closed")
    notice = query(route, holiday, service="ahipara")["meta"]["far_north"]["notices"][0]
    assert notice["detail"] == "Mon 21st\nTue closed"
    broken = ('<h2 class="feature-card--heading">Winter hours</h2>'
              '<div class="feature-card--text text-block"><p></p></div>')
    incomplete = query(route, FAR.replace("</html>", broken + "</html>"), service="ahipara")
    meta = incomplete["meta"]
    assert meta["partial"] and meta["far_north"]["skipped"] == 1
    assert meta["far_north"]["skipped_notices"] == ["Winter hours"] and "Winter hours" in meta["caution"]
    assert meta["far_north"]["notices"] == extra["notices"] and len(incomplete["results"]) == 2
    damaged_notice = FAR.replace("Reduced service", "Reduced &#xfffd;")
    meta = query(route, damaged_notice, service="ahipara")["meta"]
    assert meta["partial"] and meta["far_north"]["skipped_notices"] == ["Summer hours"]
    assert query(PAGE, service="‘Mīd–North 2’")["meta"]["service"] == "mid-north-2"
    assert not data["meta"]["partial"] and data["meta"]["skipped"] == 0
    repeated = PAGE.replace("Depart </b> East", "Depart </b> Depart East").replace(
        "Arrive </b> West", "Arrive </b> Arrive: West")
    stops = query(repeated)["results"][0]["stops"]
    assert stops[0]["stop"] == "East" and stops[-1]["stop"] == "West"
    details = ('<div><h2> Route information </h2></div><p>Wharf on request</p>'
               '<h3 class="content-heading">Please clearly signal the driver to stop.&nbsp;</h3><p>Arrange ahead</p>'
               '<h3>Alternate stops</h3><p>Wednesday</p><h3>Hail and ride</h3><p>King Street</p>'
               '<h3>Stops</h3><p>Only <a href="/">one stop</a></p><h3>Lost property</h3><p>Other</p>')
    extra = query(PAGE.replace("</html>", details + "</html>"))["meta"]["notes"]
    assert extra[1:] == ["Route information\nWharf on request",
                         "Please clearly signal the driver to stop.\nArrange ahead",
                         "Alternate stops\nWednesday", "Hail and ride\nKing Street", "Stops\nOnly one stop"]
    assert query(PAGE.replace("</html>", "<h3>Stops</h3><p></p></html>"))["error"]["code"] == 6
    more = "<h3>Alternate stops</h3><p>Arrange ahead.</p>\n<p>Weekdays only.</p><h3>Fares</h3><p>Other</p>"
    assert query(PAGE.replace("</html>", more + "</html>"))["meta"]["notes"][-1] == (
        "Alternate stops\nArrange ahead.\nWeekdays only.")
    for bad in (PAGE.replace("10:05", "10:65"), PAGE.replace("10:05", ""),
                PAGE.replace("East</td>", "East&#xfffd;</td>", 1),
                PAGE.replace("timetable-time", "other", 1), PAGE.replace("East</td>", "East�</td>", 1)):
        partial = query(bad)
        m = partial["meta"]
        assert m["partial"] and m["skipped"] == 1 and m["total_stops"] == 5
        first, second = partial["results"]
        assert first["stops"] == am["stops"][1:] and second == pm
        assert first["skipped_stops"][0]["row"] == 1 and "East" in first["warnings"][0]
    damaged = PAGE.replace("Arrive", "Depart", 1)
    assert query(damaged)["results"][0]["skipped_stops"] == [dict(row=3, stop="West")]
    middle = PAGE.replace("10:00", "TBC")
    with patch.object(cli, "fetch", return_value=middle), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["mid-north-2"]) == 0
    assert "Skipped 1" in out.getvalue() and "Middle" in out.getvalue() and " 3  12:00" in out.getvalue()


def hostile():
    for bad in ("", PAGE[:-10], PAGE.replace("timetable-time", "other"),
                PAGE.replace("</table>", '<td class="timetable-time">1:02</td></table>', 1),
                PAGE.replace("Wednesday", "Friday", 1), PAGE.replace("Kaikohe", "Wrong"),
                PAGE.replace("</html>", '<a href="/schedule?page=2">Next</a></html>'),
                PAGE.replace("</html>", '<a rel = "alternate next"></a></html>'),
                PAGE.split('<div class="timetable">')[0] + "</html>",
                PAGE.rsplit('<div class="timetable">', 1)[0] + "</html>"):
        data = query(bad)
        assert not data["results"] and data["error"]["code"] == 6
    assert query(service="unknown")["error"]["code"] == 2
    assert query(cli.nzfetch.Blocked("block"))["error"]["code"] == 4
    assert query(cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = query(cli.nzfetch.RateLimited("429", retry_after="15"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "15"


if __name__ == "__main__":
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
