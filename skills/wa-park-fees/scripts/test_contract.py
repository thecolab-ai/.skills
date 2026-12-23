#!/usr/bin/env python3
"""Offline Explore Parks WA fee schedule checks."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
ENTRY = """<p>Entry fees apply at sample parks.</p><ul><li>walk or cycle</li><li>Pass</li></ul>
<p>One exception</p><p>See the table below</p><p>Sites with a different fee structure are:</p>
<ul><li>A Park</li><li>B Park</li><li>C Park</li></ul>""" + "\n".join(SAMPLE["entry"]) + """
<div><h2>Entry fees for campers</h2></div><div><p>Sample camper condition</p></div>"""
CAMP = """<div><p>Camping fees apply at test sites per person per night</p><p>5 years</p></div>
<table><tr><th>Campground</th><th>Adult (16 years and older)</th><th>Concession</th><th>Child (6-15 years)</th></tr>
""" + "".join(SAMPLE["camping"].replace("Test", f"Test {n}") for n in range(6)) + """
<tr><td>Camping at Mitchell Falls Campground</td><td></td><td></td><td></td></tr></table>
<h3>Mitchell Falls Campground</h3><ul><li>Standard adult $5 per person, per night</li>
<li>Family 1 $8 per night</li><li>Family 2 $10 per night</li></ul>
<div><h3>Park entry fees for campers</h3><p>Pay separately</p></div>"""


def check_fees():
    def run(command, body, fault=None):
        page = f"<html><main>{body} Page last updated 2nd June, 2001</main></html>"
        with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=fault):
            return cli.run([command, "--json"])

    data = run("entry", ENTRY)
    assert data["meta"]["park_count"] == 2 and len(data["meta"]["exceptions"]) == 3
    assert data["meta"]["latest_data"] == "2001-06-02" and "over one year" in data["meta"]["warning"]
    assert data["results"][1]["standard"] == "$1.00 per person"
    assert data["results"][2]["concession"] == "N/A"
    data = run("camping", CAMP)
    assert data["meta"]["total"] == 7 and data["results"][1]["child"] == "$2.00"
    assert data["results"][-1]["rates"][-1] == "Family 2 $10 per night"
    for bad in ("", ENTRY.replace('rowspan="2"', 'rowspan="3"'), ENTRY.replace("Concession", "Child"),
                ENTRY.replace("per vehicle", "per person"), ENTRY.replace("</table>", "", 1),
                ENTRY.replace("<li>A Park</li>", ""), ENTRY + '<a rel="next">Next</a>'):
        assert run("entry", bad)["error"]["code"] == 6
    for bad in (CAMP.replace("Family 2", "Adult"), CAMP.replace("$3.00", ""),
                CAMP.replace("<li>Family 1 $8 per night</li>", ""), CAMP.replace("6-15", "6-16")):
        assert run("camping", bad)["error"]["code"] == 6
    assert run("missing", "")["error"]["code"] == 2
    assert run("entry", "", cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    assert run("entry", "", cli.nzfetch.Blocked("blocked"))["error"]["code"] == 4
    limited = run("entry", "", cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))
    assert limited["error"]["retry_after"] == "20" and limited["results"] == []


if __name__ == "__main__":
    from contract_test import run_contract_test
    check_fees()
    raise SystemExit(run_contract_test(ROOT))
