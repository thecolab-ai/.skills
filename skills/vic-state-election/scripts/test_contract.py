#!/usr/bin/env python3
"""Offline checks for final Victorian district counts."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


SEATS = ["Richmond"] + ["Seat " + chr(65 + i // 26) + chr(65 + i % 26) for i in range(87)]
INDEX = "Last updated: Friday, 18 December 2026 16:49:53 Declared / Final 88 / 88 (100%) " + "".join(
    f'<a href="{cli.PATH}/results-by-district/{s.replace(" ", "-")}-District-results" '
    f'class="results-area-link" data-area-name="{s} District">'
    '<span class="results-area__elected-name">Candidate A, Example</span></a>' for s in SEATS)


def invoke(expected, page=smoke_test.SAMPLE, args=("richmond district",), index=INDEX):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_text", side_effect=[index, page]):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.INDEX)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_counts():
    smoke_test.check_fixture()
    rows = invoke(0)
    assert rows["meta"]["latest_data"] == "2026-12-18T16:49:53+11:00"
    assert rows["meta"]["candidates"] == 3 and rows["results"][0]["district"] == "Richmond"
    for args in (["unknown"], [" "], ["Richmond", "--page", "2"]):
        invoke(2, args=args)
    for index in ("", INDEX[:-20], INDEX.replace("88 /", "87 /"), INDEX.replace("December 2026", "May 2026"),
                  INDEX.replace("Candidate A", "Candidate D"), INDEX.replace("Richmond-District", "Other")):
        invoke(6, index=index)
    invoke(6, "")
    invoke(6, smoke_test.SAMPLE.split("27,871")[0])
    for old, new in (("Richmond", "Other"), ("Candidate B", "Candidate A"), ("2,180", "1,180"),
                     ("Votes after distribution", "Preferences"), ("15,982", "15,981"),
                     ("14,007", "14,008"), ("66.55%", "33.45%"), ("<b>Candidate A", "<b>Candidate B")):
        assert old in smoke_test.SAMPLE
        invoke(6, smoke_test.SAMPLE.replace(old, new))
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(4, limited)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_counts()
        report["checks"].append("declaration, district links, counts, shares, unknown seats and errors")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
