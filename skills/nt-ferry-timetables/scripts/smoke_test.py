#!/usr/bin/env python3
"""Check both timetable layouts and a live set of departures."""
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def table(rows):
    parts = []
    for i, row in enumerate(rows):
        tag = "th" if not i else "td"
        parts.append("<tr>" + "".join(f"<{tag}>{v}</{tag}>" for v in row) + "</tr>")
    return "<table>" + "".join(parts) + "</table>"


def page(route):
    source = SAMPLE[route]
    if route == "mandorah":
        body = table(source)
    else:
        body = ("<p>Does not operate on weekends or public holidays. Subject to weather.</p>"
                + "".join(map(table, source)) + "<span>Groote Eylandt Bus Service Timetable</span>")
    return (f'<link href="{cli.URLS[route]}" rel="canonical">'
            '"dateModified":"2026-10-10T12:00:00+09:30"'
            f'<h1>{route.title()} ferry timetable</h1><span>Standard ferry timetable</span>'
            + body + "</main></html>")


def fixture():
    now = cli.datetime(2026, 12, 1, tzinfo=cli.timezone.utc)
    a = cli.parse(page("mandorah"), "mandorah", "Cullen Bay", {}, now)
    assert a["meta"]["returned"] == 3 and a["results"][0]["arrival"] is None
    assert a["results"][-1]["departure"] == "12:00 am midnight"
    b = cli.parse(page("groote"), "groote", None, {}, now)
    assert b["meta"]["returned"] == 3 and not b["meta"]["partial"]
    assert b["results"][1]["destination"] == "Numbulwar"
    assert b["results"][2]["day_label"] == "Other Days" and b["results"][2]["departure"] == "1:05pm"


def main():
    fixture()
    print("[PASS] fixture: paired departures, variable widths and midnight")
    doc = cli.run(["mandorah"])
    if "error" in doc:
        error = doc["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = doc["meta"]
    assert len(doc["results"]) == m["returned"] == 2 * (m["total_rows"] - m["skipped_count"])
    assert all(r["departure"] and r["origin"] and r["day_label"] for r in doc["results"])
    print("[PASS] live Mandorah departures", m["returned"], "page modified", m["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
