#!/usr/bin/env python3
"""Verify dated term rows offline and one published calendar live."""
import json
from datetime import date
from pathlib import Path

import cli

DATES = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/dates.json").read_text())
TODAY = date(2026, 12, 23)


def sample():
    rows = []
    for i, (teacher, student, end, *other) in enumerate(DATES, 1):
        finish = f"<p>Students - {end}</p><p>Teachers - {other[0]}</p>" if other else end
        rows.append(f"<tr><th>Term&nbsp;{i}</th><td><p>Teachers - {teacher}</p>"
                    f"<p>Students - {student}</p></td><td>{finish}</td></tr>")
    return ('<meta name="dcterms.modified" content="2026-09-29 07:38:48" />'
            '<p>Below are the school term dates for 2027.</p>'
            '<p>Gunbalanya School operates on a flexible school year, test exception.</p>'
            '<table><tr><th>Term</th><th>Start</th><th>Finish</th></tr>'
            + "".join(rows) + '</table>')


def fixtures():
    data = cli.parse(sample(), 2027, TODAY)
    assert data["meta"]["latest_data"] == "2026-09-29"
    first, second, third, fourth = data["results"]
    assert first["teacher_start"] == "2027-01-25" and first["student_start"] == "2027-01-27"
    assert second["teacher_finish"] == second["student_finish"] == "2027-06-18"
    assert third["student_start"] == "2027-07-13"
    assert fourth["teacher_finish"] == "2027-12-10" and fourth["student_finish"] == "2027-12-09"


def main():
    fixtures()
    print("[PASS] fixture student and teacher dates")
    data = cli.lookup(["2027", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(data["results"]) == 4 and data["results"][0]["student_start"].startswith("2027-")
    print("[PASS] live school dates", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
