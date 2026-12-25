#!/usr/bin/env python3
"""Verify NSW Board searches with anonymised register markup."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
FIRM = ["--firm", "architects"]
PERSON = ["--registration", "00001"]


def page(individual=False, number=None):
    s = SAMPLES["individual" if individual else "firms"]
    row = s["row"]
    count = 20 if number == 1 else 1
    body = "".join(row.replace("111", str(i + 100)).replace("Nominee", f"Nominee {i}") for i in range(count))
    nav = ""
    if number:
        nav = f'Page {number} of 2<nav aria-label="Pagination"><span aria-current="page">{number}</span>'
        if number == 1:
            nav += '<a class="next" href="/architects-register/firms?regSearchName=ARCHITECTS&amp;start=20"></a>'
        nav += "</nav>"
    return ("<html><main>" + s["heading"] + s["table"] + body + "</tbody></table>" + nav
            + '<option value="20" selected="selected">20</option></main></html>')


def no_matches(noun, args):
    """The Board's empty reply, with its own untidy label and unclosed div (24 December 2026)."""
    name, field = ("regSearchNo",) * 2 if args is PERSON else ("regSearchName", "regSearchBusName")
    return ('<html><body><form action="/architects-register"><fieldset><input type="text" name="regSearchName" size="20" '
            'placeholder="Search the register" /></fieldset></form><main><h1>Find an architect</h1><div class="search">'
            f'<p class="uk-text-danger uk-text-lead" id="no_results">There are no {noun} found '
            'that meet your search criteria.</p><form method="GET"><fieldset><div><input class="inputbox" type="text" '
            f'name="{name}" id="{field}" size="50"  value="{args[1].upper()}"  placeholder="Enter" /></div>'
            '<div><div><label for="x" />include nearby suburbs</label></div></fieldset></form></div></main></body></html>')


def run(doc, args=FIRM):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[doc]) as fetch:
        data = cli.run([*args, "--json"])
        if fetch.called:
            assert fetch.call_args.kwargs["allowed_hosts"] == {"www.architects.nsw.gov.au"}
        return data


def fixtures():
    row, = run(page())["results"]
    assert row["business_name"] == 'Example Firm T/A "Example Architects"'
    assert row["nominated_architect"] == "Example Nominee 0" and row["postcode"] == "2000"
    assert row["profile_url"].endswith("/architect/100")
    assert run(page().replace("EXAMPLE", ""))["results"][0]["suburb"] is None
    print("[PASS] fixture trading names, profile and missing locality")

    first = run(page(number=1))
    assert first["meta"]["total"] is None and first["meta"]["next_page"] == 2
    assert len({r["profile_url"] for r in first["results"]}) == 20
    last = run(page(number=2), FIRM + ["--page", "2"])
    assert last["meta"]["paging_finished"] and last["meta"]["total"] == 21
    assert last["meta"]["source_url"].endswith("&start=20")
    print("[PASS] fixture repeated business, distinct nominees and last page")

    person = run(page(True), PERSON)
    row, = person["results"]
    assert row["category"] == "Practising / Active" and row["registration"] == "00001"
    assert person["meta"]["latest_data"] is None and person["meta"]["retrieved_at"].endswith("Z")
    assert run(page(True).replace(">00001<", ">00002<"), PERSON)["error"]["code"] == 6
    print("[PASS] fixture individual category and exact number")

    for args in (["--firm", "  "], ["--registration", "1234x"], FIRM + ["--page", "0"], PERSON + ["--page", "2"]):
        assert run("", args)["error"]["code"] == 2
    for args, noun in ((FIRM, "business entities"), (PERSON, "architects")):
        empty = no_matches(noun, args)
        doc = run(empty, args)
        assert doc["results"] == [] and doc["meta"]["total"] == 0 and "unknown" in doc["meta"]["warning"]
        notice = f"There are no {noun} found that meet your search criteria."
        line = empty[empty.index('<p class="uk-text-danger'):empty.index('<form method="GET">')]
        asked = f'value="{args[1].upper()}"  placeholder="Enter"'
        for old, new in ((line, f"<!--{line}-->"), (line, f"<template>{line}</template>"), (line, f"<div hidden>{line}</div>"),
                         (line, f"<details>{line}</details>"), (line, line + "<style>#no_results{display:none}</style>"),
                         (line, line + "<p>The search is still loading</p>"), (line, line + "<div hidden/>"),
                         (line, line + '<button data-href="?page=2">Next</button>'),
                         ('type="text" name="regSearchN' + ("o" if args is PERSON else "ame") + '" id',
                          'type="hidden" name="regSearchN' + ("o" if args is PERSON else "ame") + '" id'),
                         (asked, f'value="" placeholder="{args[1].upper()}"'),
                         (notice, f"<!-- {notice} -->"), (notice, f"<span hidden>{notice}</span>"),
                         (notice, f"<template>{notice}</template>"), (args[1].upper(), "ANOTHER"),
                         (notice, notice + "<div>"), (notice, notice + "<p>Search unavailable</p>"),
                         ("</div></main>", "<table id='results'><tr><td>Example Firm</td></tr></table></div></main>"),
                         ("</main>", "<a href='?start=20' rel='next'>2</a></main>"),
                         ("</main>", "</tr></main>"), ("</main>", "<p>Unable to load results</p></main>")):
            assert old in empty, old
            assert run(empty.replace(old, new), args)["error"]["code"] == 6, new
    assert run(no_matches("business entities", FIRM), FIRM + ["--page", "2"])["error"]["code"] == 2
    assert run(page().replace("</main>", "<a href='?start=20'>Next</a></main>"))["error"]["code"] == 6
    for old, new in (("ARCHITECTS", "ANOTHER"), ("</html>", ""), ("Postcode", "Other"),
                     ("</td>", ""), ("start=20", "start=40"), ("Page 1", "Page 2"), ("<tbody>", "")):
        assert run(page(number=1).replace(old, new, 1))["error"]["code"] == 6, old
    assert run("")["error"]["code"] == 6
    print("[PASS] fixture invalid query, no results and changed layout or paging")

    assert run(cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run(cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = run(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "45"
    print("[PASS] fixture access block, timeout and retry delay")


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
