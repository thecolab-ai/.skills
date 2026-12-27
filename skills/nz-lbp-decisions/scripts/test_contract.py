#!/usr/bin/env python3
"""Test case selection, multiple decisions, omissions and failures."""
import io
import json
import re
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/decision.html").read_text(encoding="utf-8")
ARGS = ["cb00001"]


def check(reply, code=0, args=ARGS):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith(cli.BASE)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"]
    return data


def check_fixtures():
    data = check(PAGE)
    row, = data["results"]
    assert row["stage"] == "not upheld decision" and row["penalties"] == ["No action taken"]
    assert len(row["grounds"]) == 2 and all(g.endswith("not upheld") for g in row["grounds"])
    assert row["licence_classes"] == ["Carpentry"] and row["decision_date"] == "2026-09-23"
    assert row["citation"] == "[2025] BPB 00001" and "OMITTED" not in json.dumps(data)
    assert data["meta"]["source_url"] == cli.BASE + "?q=CB00001"
    another = PAGE[PAGE.index("<article"):PAGE.index("</html>")].replace(" – not upheld decision", "")
    both = PAGE.replace(">1</span> of 1", ">2</span> of 2").replace("</html>", another + "</html>")
    multiple = check(both)
    assert multiple["meta"]["total"] == 2 and multiple["results"][1]["stage"] is None
    for title, exp_cit, exp_stage in (
        ("[OMITTED] [2025] BPB CB00001 – Finalised Draft Decision", "[2025] BPB CB00001", "Finalised Draft Decision"),
        ("[OMITTED] [2019] CB00001 Substantive Decision", "[2019] CB00001", "Substantive Decision"),
        ("[OMITTED] [2019] BPB CB00001- Not Upheld Decision", "[2019] BPB CB00001", "Not Upheld Decision"),
        ("[OMITTED] [2019] CB00001 - Not-upheld", "[2019] CB00001", "Not-upheld"),
        ("[OMITTED] [2019 BPB] CB00001 – Substantive Decision", "[2019 BPB] CB00001", "Substantive Decision"),
        ("[OMITTED] CB00001 - Final Decision", "CB00001", "Final Decision"),
        ("[OMITTED] [2025] BPB 00001 – recall and reissue of Penalty order – 2", "[2025] BPB 00001", "recall and reissue of Penalty order – 2"),
    ):
        variant = check(PAGE.replace("[OMITTED] [2025] BPB 00001 – not upheld decision", title))
        assert variant["results"][0]["citation"] == exp_cit
        assert variant["results"][0]["stage"] == exp_stage
    notice = "<p>There are no results that match your search</p>"
    field = '<input type="search" name="q" value="CB00001" class="text" />'
    no_match = f"<html><body><main><h1>Past complaint decisions</h1><p>Summaries of past complaint decisions by the Board.</p><form>{field}</form>{notice}</main></body></html>"
    empty = check(no_match)
    assert empty["results"] == [] and empty["meta"]["total"] == 0
    following = "<a rel='next' href='?q=CB00001&amp;start=10'>More</a>"
    for old, new in (
            (notice, f"<!--{notice}-->"), (notice, f"<template>{notice}</template>"),
            (notice, f"<div hidden>{notice}</div>"), (notice, f"<details><summary>More</summary>{notice}</details>"),
            (notice, notice + "<p>The search is still loading</p>"), (notice, notice + "<p>Unable to load results.</p>"),
            (notice, notice + "<div hidden/>"), (notice, notice + '<button data-href="?page=2">Next</button>'),
            (notice, notice + following), (notice, notice + "</tr>"), (notice, notice + "<div><a href="),
            ("<body>", "<body><style>main p {display: none}</style>"),
            (field, field.replace('"CB00001"', '"CB00002"')), (field, field.replace("/>", "hidden />")),
            *((field, field.replace("/>", attr + " />")) for attr in
              ('aria-hidden="true"', 'disabled', 'aria-disabled="true"', 'inert')),
            (field, f"<fieldset disabled>{field}</fieldset>"),
            (field, f"<div hidden>{field}</div>"),
            (field, '<input type="hidden" name="q" value="CB00001" />'),
            (field, '<input type="search" name="q" value="" placeholder="CB00001" />')):
        assert old in no_match
        check(no_match.replace(old, new), 6)
    check(PAGE.replace("</html>", following + "</html>"), 6)
    from contract_test import assert_empty_text
    with patch.object(cli, "run", return_value=empty):
        assert_empty_text(cli.main, [], "Complaint status unknown")
    no_penalty = re.sub(r'<li[^>]*>\s*<span class="process-term">Penalty:.*?</li>\s*', "", PAGE, flags=re.S)
    assert no_penalty != PAGE and check(no_penalty)["results"][0]["penalties"] == []
    check(both.replace(" – not upheld decision", ""), 6)
    for old, new in (("CB00001</span>", "CB00002</span>"), ("of 1 results", "of 2 results"),
                     ("BPB 00001", "BPB 00002"), ("2026", "2999"), ("</html>", ""),
                     ("Penalty:", "Unknown:"), ("No action taken", ""), ("</article>", ""),
                     ('value="CB00001"', 'value=""'), ("September 23", "September 31")):
        check(PAGE.replace(old, new), 6)
    check("", 6)
    check("There are no results", 6)
    for args in (["BP00001"], ["unknown"], ["CB00001", "--page", "2"]):
        check(PAGE, 2, args)
    check(cli.nzfetch.Blocked("challenge"), 4)
    check(cli.nzfetch.FetchError("unavailable"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert check(limited, 4)["retry_after"] == "60"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("decision dates, stages, suppression, count and failures")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
