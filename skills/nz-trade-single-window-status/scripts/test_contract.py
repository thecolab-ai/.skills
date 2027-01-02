#!/usr/bin/env python3
"""Offline checks of the statement, the times, a changed page and errors."""
import json
from pathlib import Path

import cli
import customs
from contract_test import audit_skill
from fake_site import ask, check_failures, read

SITE = {cli.PAGE: read("page.html"), customs.SITEMAP: read("sitemap.xml")}


def edited(old: str, new: str) -> dict:
    text = SITE[cli.PAGE].decode()
    assert text.count(old) == 1, old
    return {**SITE, cli.PAGE: text.replace(old, new).encode()}


def check_fixtures() -> int:
    data = ask("now", site=SITE)
    row, = data["results"]
    assert row["statement"] == "TSW is operational." and row["other_headings"] == []
    assert row["times"] == [{"date_and_time": "Every Sunday from 2am to 4am", "comments": "Routine Maintenance",
                             "more": "We will update this page if maintenance goes over this time frame."}]
    meta = data["meta"]
    # 8.46pm UTC on 29 November is already the 30th in New Zealand.
    assert meta["sitemap_modified"] == "2026-11-29T20:46:54Z" and meta["latest_data"] == "2026-11-30" and not meta["partial"]
    assert any("not a test of TSW" in note for note in meta["notes"])

    # An outage in other words comes through as written, with every row and paragraph.
    down = ask("now", site=edited("<h3>TSW is operational.</h3>", "<h3>TSW is currently unavailable.</h3><p>Do not resubmit entries.</p><h3>Update 3pm</h3>"))["results"][0]
    assert down["statement"] == "TSW is currently unavailable." and down["other_headings"] == ["Update 3pm"] and "Do not resubmit" in down["text"]
    more = ask("now", site=edited("<tbody>", "<tbody><tr><td>Saturday 9 January, 8pm to 11pm</td><td>Upgrade</td><td></td></tr>"))["results"][0]
    assert [t["comments"] for t in more["times"]] == ["Upgrade", "Routine Maintenance"] and more["times"][0]["more"] is None
    blank = ask("now", site=edited("<p>Routine Maintenance</p>", ""))
    assert blank["results"][0]["times"][0]["comments"] is None
    # A standalone outage update has no Comments cell, even when it spans all columns.
    for cell in ('<td>', '<td colspan="3">'):
        extra = ask("now", site=edited("<tbody>", f"<tbody><tr>{cell}Lodgements delayed</td></tr>"))
        assert extra["meta"]["partial"] and "Lodgements delayed" in extra["results"][0]["text"]
        assert extra["results"][0]["times"] == row["times"]
    # An alert above the page, a collapsible part and text above the headline all come through.
    assert row["site_alert"] is None
    page = SITE[cli.PAGE].decode()
    strip = page if 'class="alerts-container"' in page else page.replace('<main id="main">', '<div class="alerts-container"> </div><header></header><main id="main">')
    shown = strip.replace('<div class="alerts-container">', '<div class="alerts-container"><div><p>TSW outage from 5pm today.</p></div>')
    alert = ask("now", site={**SITE, cli.PAGE: shown.encode()})
    assert alert["results"][0]["site_alert"] == "TSW outage from 5pm today." and "TSW outage" in alert["meta"]["notes"][0]
    part = '</main>', '<details><span class="accordion__label">Known issues</span><div class="accordion__content"><p>Cargo reports are delayed.</p></div></details></main>'
    panel = ask("now", site=edited(*part))["results"][0]
    assert "Known issues" in panel["other_headings"] and "Cargo reports are delayed." in panel["text"]
    above = ask("now", site=edited("<h3>TSW is operational.</h3>", "<p>Entries are failing.</p><h3>TSW is operational.</h3>"))
    assert "above the headline" in above["meta"]["notes"][0] and above["results"][0]["text"].startswith("Entries are failing.")
    # Without the headline, or with other columns, the words are still given and the answer is marked.
    plain = ask("now", site=edited("<h3>TSW is operational.</h3>", "<p>TSW is slow today.</p>"))
    assert plain["results"][0]["statement"] is None and plain["meta"]["partial"] and "TSW is slow today." in plain["results"][0]["text"]
    columns = ask("now", site=edited("<th>Comments</th>", "<th>Service</th>"))
    assert columns["meta"]["partial"] and columns["results"][0]["times"] == [] and "Every Sunday" in columns["results"][0]["text"]
    whole = SITE[cli.PAGE].decode()
    no_table = ask("now", site={**SITE, cli.PAGE: (whole.split("<table")[0] + whole.split("</table>")[1]).encode()})
    assert no_table["results"][0]["times"] == [] and not no_table["meta"]["partial"] and "lists no maintenance" in no_table["meta"]["notes"][0]

    ask("now", site=edited('<div class="rte">', '<div class="other">'), code=6)
    ask("now", site=edited("<h1> Current TSW status </h1>", "<h1>Page not found</h1>"), code=6)
    no_map = ask("now", site={**SITE, customs.SITEMAP: customs.nzfetch.FetchError("timed out")})
    assert no_map["results"][0]["statement"] and no_map["meta"]["latest_data"] == "2025-08-11" and "sitemap" in no_map["meta"]["notes"][0]
    for args in ((), ("history",), ("now", "extra")):
        ask(*args, site=SITE, code=2)
    return check_failures("now", site=SITE, url=cli.PAGE)


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
