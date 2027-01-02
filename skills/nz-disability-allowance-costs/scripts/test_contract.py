#!/usr/bin/env python3
"""Offline checks: topic names, conditions kept, partial answers and failures."""
import json
from pathlib import Path

import cli
import mapguide
from offline import ask, failures, kit, run
from smoke_test import PAGES, PROOF, RENTAL, fixture

from contract_test import audit_skill


def topics():
    listing = ask(cli, PAGES, "topics")
    names = {t["topic"]: t for t in listing["results"]}
    assert len(names) == 61 and listing["meta"]["total_in_chapter"] == 154 and not listing["meta"]["partial"]
    assert names["Mobility Parking Permits"]["group"] == "Types of costs"
    assert names["Purchase of equipment and one-off items"]["group"] == "Costs not included"
    assert "Income test" not in names
    assert len(ask(cli, PAGES, "topics", "--all")["results"]) == 154
    assert [t["slug"] for t in ask(cli, PAGES, "topics", "--match", "TOTAL  mobility")["results"]] == ["total-mobility-scheme-01"]
    none = ask(cli, PAGES, "topics", "--match", "wheelchair")
    assert none["results"] == [] and "another title" in none["meta"]["warnings"][0]
    code, out, _ = run(cli, PAGES, "topics", "--match", "wheelchair")
    assert code == 0 and "No topic titles match" in out
    renamed = {**PAGES, cli.INDEX: PAGES[cli.INDEX].replace(">Costs not included<", ">Other<")}
    changed = ask(cli, renamed, "topics")
    assert changed["meta"]["partial"] and "Costs not included" in changed["meta"]["warnings"][0]
    ask(cli, PAGES, "topics", "--match", "???", code=2)
    ask(cli, PAGES, "read", "Rental equipment", "--section", "???", code=2)
    ask(cli, renamed, "read", "no such cost", code=6)
    ask(cli, {cli.INDEX: PAGES[RENTAL]}, "topics", code=6)


def reading():
    rental, = ask(cli, PAGES, "read", "Rental equipment")["results"]
    assert rental["page_modified"] == "2026-02-09" and rental["all_sections"]
    whole = ask(cli, PAGES, "read", "Rental equipment", "--section", "Rental equipment")
    assert whole["results"][0]["sections"] == rental["sections"]
    text = "\n".join(line for s in rental["sections"] for line in s["lines"])
    for words in ("cannot get funding through Health New Zealand | Te Whatu Ora", "receipts as proof of the equipment rental costs and",
                  "cannot be paid for prostheses"):
        assert words in text, words
    law = next(s for s in rental["sections"] if s["heading"] == "Legislation")
    assert law["links"][0]["url"].endswith("DLM6783280.html")
    both = ask(cli, PAGES, "read", "rental-equipment-01", "proof of transport costs", "Rental equipment")
    assert [r["page_modified"] for r in both["results"]] == ["2026-02-09", "2026-11-30"]
    assert both["meta"]["latest_data"] == "2026-11-30" and "1000 cc" in " ".join(both["meta"]["warnings"])
    one = ask(cli, PAGES, "read", RENTAL, "proof of transport costs", "--section", "private vehicle")
    assert len(one["results"]) == 1 and "Rental equipment" in " ".join(one["meta"]["warnings"])
    for wrong in (["transport"], ["no such cost"], ["Rental equipment", "--section", "nothing"], ["a", "b", "c", "d", "e", "f"],
                  ["--colour", "x"], [" "], ["Payment"]):
        ask(cli, PAGES, "read", *wrong, code=2)
    assert "proof-of-transport-costs-01" in ask(cli, PAGES, "read", "transport", code=2)["error"]["message"]
    code, out, _ = run(cli, PAGES, "read", "proof of transport costs")
    assert code == 0 and "| Up to 1000 | 29 cents per km |" in out and "Page last changed: 2026-11-30" in out


def broken():
    down = {**PAGES, RENTAL: kit.nzfetch.FetchError("timed out")}
    part = ask(cli, down, "read", "Rental equipment", "proof of transport costs")
    assert part["meta"]["partial"] and part["meta"]["failed"][0]["topic"] == "Rental equipment" and len(part["results"]) == 1
    ask(cli, down, "read", "Rental equipment", code=5)
    for old, new in (("</html>", ""), ('id="content"', 'id="other"'), ("<h1>", "<h9>"), ("cc rating", "cc \ufffd")):
        ask(cli, {**PAGES, PROOF: PAGES[PROOF].replace(old, new)}, "read", "proof of transport costs", code=6)
    undated = ask(cli, {**PAGES, PROOF: PAGES[PROOF].replace("2026-11-30", "soon")}, "read", "proof of transport costs")
    assert "latest_data" not in undated["meta"] and undated["results"][0]["page_modified"] is None
    asked = []

    def once_short(url):  # one unusable reply is asked for again
        asked.append(url)
        return PAGES[url][:3000] if url == RENTAL and asked.count(url) == 1 else PAGES.get(url)

    assert len(ask(cli, once_short, "read", "Rental equipment")["results"]) == 1 and asked.count(RENTAL) == 2
    failures(cli, "topics")
    failures(cli, "read", "Rental equipment")


def layout():
    """Merged cells repeat, hidden text goes, and words split across tags keep their spaces."""
    html = ('<html><meta name="DC.Date.modified" content="2026-01-02"><div id="content"><h1>T</h1><p>May <b>not</b><i> be</i> paid'
            '<span style="display: none">secret</span><br>Next</p><table><tr><td rowspan="2">A</td><td colspan="2">b</td></tr>'
            '<tr><td>c<td>d</tr></table><ol><li>one<ul><li>deep</li></ul></li><li>two</li></ol></div></html>')
    section, = mapguide.parse(html, mapguide.ROOT)["sections"]
    assert section["tables"] == [[["A", "b", "b"], ["A", "c", "d"]]], section
    assert section["lines"] == ["May not be paid", "Next", "[table 1]", "1. one", "  - deep", "2. two"], section


def visible_table():
    import mapguide
    html = ('<html><meta name="DC.Date.modified" content="2026-02-30"><div id="content"><h1>T</h1>'
            '<table><tr hidden><td>old</td></tr><tr><td>new</td><td hidden>old</td></tr></table></div></html>')
    page = mapguide.parse(html, mapguide.ROOT)
    assert page["page_modified"] is None and page["sections"][0]["tables"] == [[["new"]]]


if __name__ == "__main__":
    visible_table()
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixture()
    topics()
    reading()
    broken()
    layout()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
