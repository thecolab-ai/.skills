#!/usr/bin/env python3
"""Check Charlotte Pass fixtures, repeated run names and live tabs."""
from datetime import date
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def tab(i, table):
    extra = "<p>OPEN</p>" if i else ""
    markup = f'<div class="et_pb_tab et_pb_tab_{i} clearfix"><div class="et_pb_tab_content">{extra}'
    markup += '<h4>Lift Status: CLOSED</h4><div role="table">'
    for n, row in enumerate(table, 1):
        markup += "<div class='dvmd_tm_tblock dvmd_tm_rblock'>"
        for j, value in enumerate(row):
            col, idx = (j + 1) // 2, 0 if j % 2 else n
            last = "dvmd_tm_row_last" if n == len(table) and j in (0, 8) else ""
            markup += (f'<div class="dvmd_tm_col_{col} dvmd_tm_row_{idx} {last}">'
                       f'<div class="dvmd_tm_cdata">{value}<br></div></div>')
        markup += "</div>"
    return markup + "</div></div></div>"


DOC = """<html><p>Last updated: 27 October 2026</p>
<p><strong>LIFTS OPEN</strong></p><p>0</p>
<p><strong>GROOMED RUNS</strong></p><p>Closed for the Winter 2026 season.</p>
<p>Lift opening times (subject to conditions)</p>
<p>Basin Poma: Open 8.30am – 4.30pm</p><p>Kosi Carpet: Open 8.30am – 4.30pm</p></div>
<ul class="et_pb_tabs_controls clearfix">
<li class="et_pb_tab_0"><a href="#">Kosi Carpet</a></li>
<li class="et_pb_tab_1"><a href="#">Basin Poma</a></li></ul>
""" + "".join(tab(i, table) for i, table in enumerate(SAMPLE["tables"])) + "</html>"


def check_fixture():
    stamp, count, _, warnings, lifts = cli.parse(DOC, date(2026, 12, 23))
    assert stamp == "2026-10-27" and count == 0 and len(warnings) == 2
    assert [r["runs"][0]["name"] for r in lifts] == ["Easy Starter", "Easy Starter"]
    assert len(lifts[1]["runs"]) == 2 and lifts[1]["runs"][1]["name"] == "Lucy's Lane"
    assert lifts[1]["additional_label"] == "OPEN" and lifts[1]["lift_status_label"] == "CLOSED"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] network error", data["error"]["message"])
    else:
        assert data["results"] and data["meta"]["total_lifts"] == len(data["results"]), data.get("error")
        assert data["meta"]["current_operations"] is None
        print("[PASS] live tabs", data["meta"]["total_run_rows"])
