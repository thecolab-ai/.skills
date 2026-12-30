#!/usr/bin/env python3
"""Check repository contracts and run the offline course intake fixtures."""
import calendar
from datetime import date
import json
from pathlib import Path

import cli

from smoke_test import fixtures
from contract_test import audit_skill


def study_labels():
    body = ('<li class="courselevel"><span class="info-label">Level 6</span></li>'
            '<li class="credits"><span class="info-label">15 Credits</span></li>'
            '<li class="workload workload-weeks"><div class="greyblock__icon" aria-hidden="true"></div>'
            '<span class="info-label">16 weeks</span><button>More</button>12 teaching weeks</li>'
            '<li class="workload workload-hours"><span class="info-label">Workload - Approximately '
            '10 hours per <span class="info-label__nowrap">week<button>More</button></span></span></li>')
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    url = cli.BASE + "ex101-example/"
    cells = sample["offered"] + "".join(sample["unavailable"].replace("MONTH", m) for m in calendar.month_abbr[2:])
    page = (f'<html><link rel="canonical" href="{url}"><meta name="op_externalcode" content="EX101">'
            '<meta name="op_title" content="Example"><h1 class="hero-block__heading--text Course">Example</h1>'
            '<h2>EX101</h2>' + body + '<li class="availability-bar"><table class="coure-availabilities-table">'
            '<caption>Monthly course availability for upcoming periods</caption><tr>' + cells + '</tr></table></li></html>')
    meta = cli.parse(page, url, date(2027, 1, 1))["meta"]
    assert meta["level"] == 6 and meta["credits"] == 15
    assert meta["duration_weeks"] == 16 and meta["approx_hours_per_week"] == 10
    for malformed in (body + body, body.replace("16 weeks", "16 or 18 weeks"),
                      body.replace('<li class="workload workload-weeks"', '<li hidden class="workload workload-weeks"')):
        assert cli.study_details(malformed)["duration_weeks"] is None
    assert not any(cli.study_details("").values())
    # A help button can separate two contradicting summary labels.
    duplicate = body.replace("12 teaching weeks", '<span class="info-label">18 weeks</span>')
    assert cli.study_details(duplicate)["duration_weeks"] is None


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixtures()
        study_labels()
        result["checks"].append("study details, costs, intakes and failure fixtures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
