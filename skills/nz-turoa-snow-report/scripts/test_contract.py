#!/usr/bin/env python3
"""Exercise report age, visible labels and malformed rows offline."""
import json
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from smoke_test import PAGE, ROOT, cli, fixture, run
from contract_test import audit_skill


def check_empty():
    items = [line for line in PAGE.splitlines() if 'role="listitem"' in line]
    empty = PAGE
    for item in items:
        empty = empty.replace(item, "")
    stamp, = [line for line in PAGE.splitlines() if "Updated on:" in line]
    run(PAGE.replace(stamp, "<!--" + stamp + "-->"), 6)
    run(empty, 6)
    mixed = run(PAGE.replace(items[-1], ""))
    assert mixed["meta"]["section_totals"]["Services"] is None and len(mixed["results"]) == 4
    assert mixed["meta"]["partial"] and "Services list" in mixed["meta"]["skipped"]
    run(empty.replace('role="list"', 'role="grid"'), 6)
    run(empty.replace('w-dyn-items">', 'w-dyn-items">Unavailable'), 6)


def check_depth_note():
    note = "Snow depth is measured at A &amp; B."
    footer = '<div class="margin-bottom-2"><p class="text-size-tiny">' + note + '</p></div>'
    page = PAGE.replace('</div></div>\n<div class="weather-report-halfcontent"><div><h6>Road',
                        '</div>' + footer + '</div>\n<div class="weather-report-halfcontent"><div><h6>Road')
    meta = run(page)["meta"]
    assert meta["snow_depth_note"] == "Snow depth is measured at A & B." and not meta["skipped_count"]
    with patch.object(cli, "lookup", return_value=run(page)), redirect_stdout(StringIO()) as out:
        assert cli.main([]) == 0 and meta["snow_depth_note"] in out.getvalue()
    assert run(PAGE.replace("Limited", note))["meta"]["snow_depth_note"] is None
    meta = run(page.replace(note, "<del>old</del>").replace("lift-grid", "changed", 1))["meta"]
    assert meta["snow_depth_note"] is None and meta["reported_snow_cm"]["Upper Snow Base"] == 42
    assert meta["skipped_count"] == 2 and meta["skipped"] == ["Snow depth note", "Lifts row 1 (Chair)"]
    hidden = page.replace('<div class="weather-report-halfcontent"><div><h6>Snow',
                          '<div hidden class="weather-report-halfcontent"><div><h6>Snow')
    assert run(hidden)["meta"]["snow_depth_note"] is None
    damaged = run(page.replace("A &amp; B", "A &#xfffd; B"))["meta"]
    assert damaged["snow_depth_note"] is None and damaged["skipped"] == ["Snow depth note"]
    misplaced = PAGE.replace('<div class="snow-grid">', footer + '<div class="snow-grid">')
    assert run(misplaced)["meta"]["reported_snow_cm"] == run(PAGE)["meta"]["reported_snow_cm"]
    run(PAGE.replace("</html>", '<a href="?page=2">More</a></html>'), 6)


def check_redirects():
    body = PAGE.encode()

    def read(destination, payload=body):
        def reply(url, **kwargs):
            return payload, "text/html", destination(url)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            data = cli.lookup([])
        return data.get("error", {}).get("code", 0)

    assert read(lambda url: url + "/") == 0
    assert read(lambda url: url + "/maintenance") == 6
    assert read(lambda url: url, b"") == 6


if __name__ == "__main__":
    check_depth_note()
    check_redirects()
    check_empty()
    report = audit_skill(ROOT)
    fixture()
    for arg in ("Chair", "road", "--page", "--limit", "--js"):
        run(args=[arg], expected=2)
    for page in ("", PAGE[:-10], PAGE * 2, PAGE + "<a rel='next'>", PAGE + "?board_page=2",
                 PAGE.replace("Lifts", "Pistes"), PAGE.replace("Updated on", "Changed on"),
                 PAGE.replace("17/07/2026", "18/07/2026"), PAGE.replace("17/07/2026", "31/06/2026"),
                 PAGE.replace("17/07/2026 11", "05/04/2026 02"), PAGE.replace("lift-grid", "")):
        run(page, 6)
    parent = '<div class="margin-bottom-2 margin-xsmall">'
    for attr in ('hidden', 'style="display: none"', 'style="visibility:hidden"', 'aria-hidden="true"',
                 'style="opacity:0"'):
        run(PAGE.replace(parent, parent[:-1] + " " + attr + ">"), 6)
    for section in cli.GROUPS:
        wrapper = "snow-report-column" if section in ("Services", "Lifts") else "weather-report-halfcontent"
        start = f'<div class="{wrapper}"><div><h6>{section}</h6>'
        for attr in ("hidden", 'style="display:none"', 'class="w-condition-invisible"'):
            for tag in ("<div", "<h6"):
                hidden = start.replace(tag, tag + " " + attr, 1)
                data = run(PAGE.replace(start, hidden))
                assert data["meta"]["partial"] and data["meta"]["skipped"] == [section + " list"]
                assert {r["section"] for r in data["results"]} == set(cli.GROUPS) - {section}
                assert len(data["results"]) == (3 if section == "Lifts" else 4)
    for stamp in ("17/07/2026 05", "16/07/2026 11", "04/01/2026 11"):
        meta = run(PAGE.replace("17/07/2026 11", stamp))["meta"]
        assert meta["stale"] and "Stale" in meta["warning"] and meta["current_conditions"] == "unknown"
        assert meta["latest_data"].endswith("+13:00" if "01/2026" in stamp else "+12:00")
    chair = next(line for line in PAGE.splitlines() if ">Chair<" in line)
    for old, new in (("Chair", ""), ("Until 3pm", "�"), ("Open", "Closed"),
                     ("Open", "<s>Open</s>"), ("Open", ""), ("Open", "Maybe"),
                     ('role="listitem"', "hidden"), ('class="w-condition-invisible"', ""),
                     ("<h5>", "<h5 hidden>"), ("_status.svg", "_closed.svg")):
        data = run(PAGE.replace(chair, chair.replace(old, new)))
        assert data["meta"]["partial"] and data["meta"]["returned"] == 4, old
        assert data["results"][0]["name"] == "Carpet" and data["meta"]["skipped"]
    assert run(PAGE.replace(chair, chair + chair))["meta"]["returned"] == 4
    for old, new in (("14cm", ""), ("14cm", "14in"), ("7 Days", "8 Days"), ("14cm", "<del>14cm</del>")):
        meta = run(PAGE.replace(old, new))["meta"]
        assert meta["partial"] and len(meta["reported_snow_cm"]) == 3 and "7 Days" not in meta["reported_snow_cm"]
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        assert run(exc, code)["error"].get("retry_after") == exc.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
