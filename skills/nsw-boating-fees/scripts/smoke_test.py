#!/usr/bin/env python3
"""Read compact NSW fee table fixtures and one live schedule."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
TODAY = date(2026, 12, 23)


def row(values, tag="td"):
    return "<tr>" + "".join(f"<{tag}>{value}</{tag}>" for value in values) + "</tr>"


def fixture(schedule):
    doc = ('<html><meta property="article:modified_time" content="2026-07-01">'
           '<meta name="dcterms.modified" content="2026-07-01">')
    if schedule == "registration":
        doc += ("<h1>Fees and concessions for boat and vessel registration</h1>"
                "<h2>Registration and renewal fees and concessions</h2>12-month registration. Fees rounded. GST."
                "<h2>Vessel registration</h2><p><strong>Effective 1 July 2026</strong></p>")
    else:
        doc += ("<h1>Fees for boat or PWC licence</h1>"
                "These fees are effective 1 July 2026. They include GST where relevant.")
    for key in cli.TABLES[schedule]:
        header = row(cli.COLUMNS.get(key, ["Type", "Amount"]), "th")
        body = "".join(row(cells) for cells in SAMPLE[key])
        doc += f"<table><thead>{header}</thead><tbody>{body}</tbody></table>"
    if schedule == "registration":
        doc += ("<h2>Transfer registration</h2><p>Transfer within 14 days.</p>"
                "<p>The Boatcode Agent may charge additional fees for travel time and expenses.</p>")
    return doc + ("<ul><li>Concession holders get a discount. Pensioner Concession Card, DVA Gold card"
                  "<ul><li>impairment points.</li></ul></li></ul></html>")


def check_fixture():
    rows, _ = cli.parse(fixture("licence"), "licence", TODAY)
    assert rows[6]["amounts_aud"]["PWC"] == "$2,077"
    assert rows[-1]["amounts_aud"]["Cost"] == "$22"
    rows, notes = cli.parse(fixture("registration"), "registration", TODAY)
    assert rows[0]["amounts_aud"] == {"Fee": "$94", "Concession": "$46"}
    assert notes["effective_from"] == "2026-07-01" and "travel" in notes["boatcode_note"]
    print("[PASS] both schedules")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["registration", "--table", "boatcode", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    if code:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["results"][0]["item"] == "Affix new HIN"
    assert "incl GST" in data["results"][0]["amounts_aud"]["Amount"]
    print("[PASS] live Boatcode", data["meta"]["returned"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
