#!/usr/bin/env python3
"""Offline repository and pool schedule contracts."""
import json
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_redirects():
    url = cli.LANES
    reply = (b"page", "text/html")
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(*reply, canonical)):
        assert cli.fetch_text(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(*reply, url.removesuffix("/") + "/maintenance")), \
            TestCase().assertRaisesRegex(ValueError, "Redirect"):
        cli.fetch_text(url)


def check_schedules(lanes, hours):
    from smoke_test import run
    rule = "Outside reserved sessions, all 6 lanes are open to the public."
    lesson = """<div>Weekdays · Monday-Friday</div>
    <div>9:00 AM – 12:30 PM</div><div>Reserved — Lessons</div>
    <div>All other times</div><div>Open for use</div>
    <div>Weekends · Saturday &amp; Sunday</div>
    <div>2:00 PM onwards</div><div>Open for use</div>
    <strong>School holidays and busy periods</strong>"""
    lanes = lanes.replace("</body>", lesson + rule + "</body>").replace("Monday – Friday.", "Monday—Friday.")
    highlight = ('<div class="olyhh-bar"><div><div><strong>Fri 18 Dec, 3pm</strong>'
                 '<span>Spa and toddlers&#8217; pool close</span></div></div></div>')
    hours = hours.replace("</body>", highlight + "</body>").replace("7am &ndash; 6pm", "TBC")
    with patch.object(cli, "fetch_text", side_effect=[lanes, hours]):
        code, data = run()
        meta = data["meta"]
        assert code == 0 and meta["outside_reservations"] == rule
        assert "School holidays" in meta["warning"]
        entries = meta["learners_pool"]["entries"]
        assert len(entries) == 3 and entries[0]["status"] == "Reserved — Lessons"
        assert entries[2]["local_time"] == "2:00 PM onwards"
        holiday = meta["holiday_schedule"]
        assert holiday["total"] == 2 and holiday["skipped"] == ["Saturday 2 January"]
        assert holiday["skipped_count"] == 1 and "Saturday 2 January" in meta["warning"]
        assert holiday["highlights"] == [dict(day_label="Fri 18 Dec, 3pm", notice="Spa and toddlers’ pool close")]

    malformed = hours.replace("<tbody>", '<tbody><tr><th scope="row">Tuesday</th></tr>', 1)
    duplicate = lanes.replace(">Early Morning<", ">Morning<")
    with patch.object(cli, "fetch_text", side_effect=[duplicate, malformed.replace("2026 – 27", "2026-27")]):
        code, data = run()
        assert code == 0 and [r["period"] for r in data["results"]] == ["Saturday"]
        assert data["meta"]["skipped_periods"] == ["Morning", "Morning"]
        assert data["meta"]["holiday_schedule"]["skipped"] == ["Tuesday", "Saturday 2 January"]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            (lanes.encode(), "text/html", cli.LANES), (hours.encode(), "text/html", cli.BASE)]):
        assert run()[0] == 6

    broken = lanes.replace("<div>Early Morning", "<td><div>Early Morning").replace("<div>Morning", "</td><td><div>Morning")
    broken = broken.replace("<div>Weekends", "</td><div>Weekends").replace("<div>3 reserved</div>", "")
    broken = broken.replace("9:00 AM – 12:30 PM", "bad time")
    with patch.object(cli, "fetch_text", side_effect=[broken, hours]):
        code, data = run()
        meta = data["meta"]
        assert code == 0 and len(data["results"]) == 2 and meta["outside_reservations"] is None
        assert meta["skipped_count"] == 1 and "Early Morning" in meta["warning"]
        assert meta["learners_pool"]["skipped_count"] == 1 and "bad time" in meta["warning"]
        assert len(meta["learners_pool"]["entries"]) == 2


def check_edges():
    from smoke_test import run
    root = Path(__file__).resolve().parents[1] / "tests/fixtures"
    lanes = (root / "lanes.html").read_text()
    hours = (root / "hours.html").read_text()
    bar = ('<div class="olyhh-bar"><div class="in"><div><strong>18 Dec</strong> '
           '<span>Spa <em>closed</em></span></div> <div><strong>19 Dec</strong>'
           '<span>Pool closed</span></div> </div></div>')
    hours = hours.replace("</body>", bar + "</body>")
    with patch.object(cli, "fetch_text", side_effect=[lanes, hours]):
        _, data = run()
        assert [x["notice"] for x in data["meta"]["holiday_schedule"]["highlights"]] == [
            "Spa closed", "Pool closed"]
    with patch.object(cli, "fetch_text", side_effect=[lanes, hours.replace("<span>Pool closed</span>", "")]):
        _, data = run()
        assert "19 Dec" in data["meta"]["warning"] and "highlight" in data["meta"]["warning"]
        assert data["meta"]["holiday_schedule"]["total"] == 3
    with patch.object(cli, "fetch_text", side_effect=[lanes.replace("6:00 – 8:00", "6:00 8:00"), hours]):
        _, data = run()
        assert data["meta"]["skipped_periods"] == ["Early Morning"]


if __name__ == "__main__":
    check_edges()
    check_redirects()
    import re
    from smoke_test import run
    root = Path(__file__).resolve().parents[1] / "tests/fixtures"
    lanes = (root / "lanes.html").read_text()
    check_schedules(lanes, (root / "hours.html").read_text())
    weekdays = re.sub(r"(?<=Sunday\.</div>).*?(?=<div>Learners Pool)", "", lanes, flags=re.S)
    blank = re.sub(r"(?<=Friday\.</div>).*?(?=<div>Weekends)", "", weekdays, flags=re.S)
    with patch.object(cli, "fetch_text", side_effect=[weekdays, (root / "hours.html").read_text()]):
        code, data = run()
        assert code == 0 and len(data["results"]) == 2 and data["meta"]["holiday_schedule"]
        assert data["meta"]["partial"] and "Weekends" in data["meta"]["warning"]
    for page in (lanes.replace("</html>", '<link REL = next href="?offset=12"></html>'), blank, blank.replace("Weekends", "Maintenance")):
        with patch.object(cli, "fetch_text", return_value=page):
            assert run()[0] == 6
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
