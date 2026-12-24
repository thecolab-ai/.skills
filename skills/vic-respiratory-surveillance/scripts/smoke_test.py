#!/usr/bin/env python3
"""Check extracted source facts in synthetic markup before probing live data."""
import io
import json
from pathlib import Path
import zipfile

import cli


def sample():
    return json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def link(date="11 December 2026", kind="Word"):
    ext = "docx" if kind == "Word" else "pdf"
    return (f'<a aria-label="{cli.TITLE} - {date} File type: {kind}. Size: 1 MB." '
            f'href="/sites/default/files/2026-12/report.{ext}">Report</a>')


def document(s, extra="", coverage=("85", "85")):
    lines = [cli.TITLE + s["published"],
             f"Data are presented as at {s['as_at']} for the week ending {s['ending']}."]
    for disease, level in s["activity"].items():
        lines.append(f"{disease} activity is {level}")
    for disease, percent in zip(("Influenza", "RSV"), coverage):
        lines.append(f"{disease} notifications presented in this report are reported from a subset "
                     f"of laboratories in Victoria, generally comprising around {percent}% of total {disease} notifications.")
    for name, pair in s["counts"].items():
        for i, count in enumerate(pair):
            week = ("two weeks ago", "last week")[i]
            if name.startswith("influenza"):
                lines.extend([f"There were {count:,} cases of", f"{name} notified {week}"])
            else:
                lines.append(f"There were {count} notified {name} cases {week}")
            lines.append(s["periods"][i])
    lines.append(extra)
    xml = "".join(f"<p><r><t>{line}</t></r></p>" for line in lines)
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as archive:
        archive.writestr("word/document.xml", f"<document><p><txbxContent>{xml}</txbxContent></p></document>")
    return body.getvalue()


def fixture():
    day, url = cli.latest(link() + link("27 November 2026"), cli.date_of("23 Dec 2026"))
    assert day.isoformat() == "2026-12-11" and url.endswith(".docx")
    records, as_at, end, coverage = cli.parse_report(document(sample()), day)
    assert "85%" in coverage
    assert as_at.isoformat() == "2026-12-09" and end.isoformat() == "2026-12-05"
    assert len(records) == 5
    assert records[0]["notified_cases"] == 620
    assert records[1]["previous_notified_cases"] == 1593
    assert records[2]["disease_activity"] == "low-moderate"
    assert records[4]["previous_week_ending"] == "2026-11-28"


def main():
    fixture()
    print("[PASS] fixture: report dates, weekly counts, activity and coverage")
    data = cli.run(["--json"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert "error" not in data, data
    assert len(data["results"]) == 5
    assert all(r["week_ending"] == data["meta"]["latest_data"] for r in data["results"])
    print("[PASS] live: five series for", data["meta"]["latest_data"])


if __name__ == "__main__":
    main()
