#!/usr/bin/env python3
"""Check all schedule layouts and one live rates page."""
from datetime import date
import json
from pathlib import Path

import cli


def pages():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())

    def row(items, tag="td"):
        return "<tr>" + "".join(f"<{tag}>{v}</{tag}>" for v in items) + "</tr>"

    sections = {
        "hamilton": '<p>Last updated <span>5 October 2026</span></p><a>When are my rates due?</a>'
        + "".join(f"<p>2026/27 Instalment {i}\u2003{d}</p>" for i, d in enumerate(sample["hamilton"], 1))
        + '<div class="panel"></div>',
        "upper-hutt": '<p>The current rating year starts on 1 July 2026 and will end on 30 June 2027.</p><table>'
        + row(["Instalment", "Invoice sent", "Invoice due"], "th")
        + "".join(row(v) for v in sample["upper-hutt"]).replace("1 March", "1&nbsp; March") + "</table>",
        "tasman": "<h2>When are rates due?</h2><p>The 2026/2027 rates instalments due dates are:</p><table>"
        + row([f"Instalment {n}" for n in range(1, 5)]) + row(sample["tasman"])
        + "</table><h2>Penalties</h2><table><tr><td>21 August 2026</td></tr></table>",
    }
    return {k: f'<html><link rel="canonical" href="{cli.SOURCES[k][1]}">{s}</html>'
            for k, s in sections.items()}


def fixture():
    for key, source in pages().items():
        period, _, rows, skipped = cli.parse(source, key, date(2026, 12, 23))
        assert period == "2026/2027" and not skipped and len(rows) == 4
        if key == "hamilton":
            assert rows[0]["due_date"] == "2026-09-03" and rows[3]["due_date"] == "2027-05-27"
        elif key == "upper-hutt":
            assert rows[2] == {"instalment": 3, "due_date": "2027-03-01", "invoice_sent_month": "January"}
        else:
            assert rows[0]["due_date"] == "2026-08-20" and rows[2]["due_date"] == "2027-02-22"


def main():
    fixture()
    print("[PASS] fixture: all three rating calendars")
    data = cli.lookup(["tasman"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return error["code"]
    meta = data["meta"]
    assert meta["paging_complete"] and not meta["partial"], meta["skipped"]
    assert len(data["results"]) == meta["total"] == 4
    print("[PASS] live Tasman", meta["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
