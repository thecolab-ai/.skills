#!/usr/bin/env python3
"""Offline checks of the list, each schedule layout, dates that cannot be right, lost documents and errors."""
import json
from pathlib import Path

import cli
import customs
from contract_test import audit_skill
from fake_pdf import pdf
from fake_site import ask, check_failures, read

API = f"{customs.SITE}/api/listing/items?category=bf9f2e15f08b4a3992acb1395948bfa6&pageNumber=1&pageSize=100&sortAscending=true&sortBy=Recent"
LISTED, NOTICES = json.loads(read("list.json")), json.loads(read("notices.json"))
ADDRESS = {number: customs.SITE + row["url"] for row in LISTED["results"] for number in [f"{'advert' if 'dvert' in row['title'] else 'approval'}-"
           + "-".join(cli.NUMBER.search(row["title"]).groups())]}
SCAN = pdf([[], []])
SITE = {cli.LIST: read("page.html"), API: read("list.json"), **{url: SCAN for url in ADDRESS.values()},
        **{ADDRESS[name]: pdf(pages, 300) for name, pages in NOTICES.items()}}


def listed(rows: list) -> dict:
    return {**SITE, API: json.dumps({**LISTED, "totalResults": len(rows), "results": rows}).encode()}


def notice(name: str, **site) -> tuple[list, dict, dict]:
    data = ask("read", ADDRESS[name], site={**SITE, **site})
    assert "Example" not in json.dumps(data) and "A Person" not in json.dumps(data), "an address or an official's name came through"
    row, = data["results"]
    return row["entries"], row, data["meta"]


def changed(name: str, old: str, new: str) -> dict:
    """The same notice with one word printed differently."""
    pages = [[[(x, text.replace(old, new)) for x, text in row] if not isinstance(row, str) else row for row in page] for page in NOTICES[name]]
    assert pages != [[[tuple(cell) for cell in row] if not isinstance(row, str) else row for row in page] for page in NOTICES[name]], old
    return {ADDRESS[name]: pdf(pages, 300)}


def check_fixtures() -> int:
    data = ask("list", site=SITE)
    assert [r["number"] for r in data["results"]][:3] == ["2026/34", "2026/34", "2025/06"] and data["results"][-1]["number"] == "2020/02"
    assert any("loaded together" in n for n in data["meta"]["notes"]) and len(data["results"]) == 10
    assert {r["kind"] for r in ask("list", "--kind", "approval", "--year", "2020", site=SITE)["results"]} == {"approval"}
    assert ask("list", "--limit", "1", site=SITE)["meta"]["truncated"]
    odd = ask("list", site=listed([{**LISTED["results"][0], "title": "Other", "url": "/media/abc/other.pdf"}, {**LISTED["results"][1], "url": None}]))
    assert odd["results"][0]["number"] is None and odd["meta"]["partial"] and odd["meta"]["skipped"] == 1
    ask("list", site=listed([]), code=6)

    unnumbered = {**LISTED["results"][0], "title": "Advertisement", "url": "/media/abc/other.pdf"}
    ask("list", "--year", "2026", site=listed([unnumbered]), code=6)
    assert ask("list", "--year", "2026", site=listed([unnumbered, LISTED["results"][1]]))["meta"]["partial"]
    ask("list", site={**SITE, API: json.dumps({**LISTED, "error": "temporarily unavailable"}).encode()}, code=6)
    missing_ids = listed([{**r, "id": None} for r in LISTED["results"]])
    assert len(ask("list", site=missing_ids)["results"]) == len(LISTED["results"])

    # An advertisement: stacked tariff items, the applicant without its address, and a closing date that cannot be right.
    (entry,), row, meta = notice("advert-34-2026")
    assert entry["tariff_items"] == ["6203.2", "6203.3", "6203.4", "6204.2", "6204.3", "6204.6", "6217.1"]
    assert entry["goods"].startswith("Uniforms and coloured belts") and entry["goods"].endswith("jackets or belts.")
    assert (entry["reference"], entry["applicant"], entry["category"], entry["part_2_ref"]) == ("312555G", "Christchurch Martial Arts Supplies Limited", "A", "99")
    assert row["dated"] == "2026-12-10" and row["objections_close"] == "2026-01-19" and not meta["partial"]
    assert any("19 January 2026) before its own date (10 December 2026)" in n for n in meta["notes"])
    # Approved, withdrawn and declined rows are told apart, and ".." is null rather than a value.
    entries, row, _ = notice("approval-49-2020")
    assert [(e["decision"], e["reference"], e["duty_normal"], e["effective_from"], e["effective_to"]) for e in entries] == [
        ("Tariff Concessions Approved", "311109B", "Free", "05/20", None), ("Tariff Concession Approvals Withdrawn", "988645B", None, None, "12/20")]
    (entry,), row, _ = notice("approval-34-2020")
    assert entry["decision"] == "Applications for Tariff Concessions Declined" and entry["reference"] == "311040A" and row["dated"] == "2020-08-17"
    # Goods that touch the applicant's name, and tariff chapters in place of items.
    entries, row, _ = notice("advert-18-2020")
    assert entries[2]["applicant"] == "Mercer Assets Limited" and "associated buildings\n(namely" in entries[2]["goods"]
    assert entries[2]["tariff_items"][0] == "Chapter 39" and len(entries[2]["tariff_items"]) == 14 and row["objections_close"] == "2020-06-23"
    # The reference printed under the wrong heading, a schedule with no tariff item column, a reference broken in two.
    assert [(e["reference"], e["part_2_ref"]) for e in notice("advert-33-2021")[0]] == [("311383D", "99"), ("311384B", "99"), ("311385L", "99")]
    entries, _, meta = notice("advert-26-2023")
    assert entries[0]["goods"] == "Polyem ... 40" and entries[0]["tariff_items"] == [] and not meta["partial"] and len(entries) == 8
    entries, _, meta = notice("approval-10-2021")
    assert [e["reference"] for e in entries[1:4]] == ["311191B", "311216A", "311202A"] and entries[2]["tariff_items"] == ["8544.49.10", "8544.49.90"]
    assert entries[-1]["tariff_items"] == ["27.10", "32.09", "34.02", "34.03", "38.24"] and len(entries) == 14 and not meta["partial"]

    # A row that cannot be read is named and the rest still come back. Nothing moves to the wrong row.
    entries, _, meta = notice("approval-49-2020", **changed("approval-49-2020", "988645B", "98-645"))
    assert len(entries) == 1 and meta["partial"] and any("98-645" in n for n in meta["notes"])
    entries, _, meta = notice("advert-18-2020", **changed("advert-18-2020", "311039H", "31-039"))
    assert len(entries) == 2 and entries[1]["goods"].endswith("grade\nplywood") and meta["skipped"] == 1 and any("Chapter 39) Twelve" in n for n in meta["notes"])
    _, row, meta = notice("advert-18-2020", **changed("advert-18-2020", "2020", "soon"))
    assert row["objections_close"] is None and any("no closing date" in n for n in meta["notes"])
    entries, _, meta = notice("advert-18-2020", **changed("advert-18-2020", "Limited", "Smith"))
    assert entries[2]["applicant"] is None and any("not plainly an organisation" in n for n in meta["notes"])
    ask("read", ADDRESS["approval-02-2020"], site=SITE, code=6)

    data = ask("search", "colostrum", "--year", "2020", site=SITE)
    row, = data["results"]
    assert row["reference"] == "311046L" and row["url"] == ADDRESS["advert-18-2020"] and row["objections_close"] == "2020-06-23"
    assert data["meta"]["partial"] and data["meta"]["notices_unread"] == 1 and any("approval 2020/02 (page 1" in n for n in data["meta"]["notes"])
    assert ADDRESS["approval-02-2020"] in str(data["meta"]["notes"])
    # No successful empty search when the only notice was unreadable.
    scan = ask("search", "uniforms", "--notices", "1", site={**SITE, ADDRESS["advert-34-2026"]: SCAN}, code=6)
    assert ADDRESS["advert-34-2026"] in scan["error"]["message"]
    assert {r["reference"] for r in ask("search", "--item", "8422.40.09", site=SITE)["results"]} == {"988645B", "311039H"}
    assert {r["reference"] for r in ask("search", "--item", "8422", site=SITE)["results"]} == {"311109B", "988645B", "311039H"}
    # A notice that prints a broad item covers the full one asked for, as "Chapter 84" did above.
    assert "312555G" in {r["reference"] for r in ask("search", "--item", "6203.21.00", site=SITE)["results"]}
    assert {r["reference"] for r in ask("search", "mercer", "--item", "8413.70", site=SITE)["results"]} == {"311039H"}
    data = ask("search", "martial arts", "--notices", "1", site=SITE)
    assert any("misprint" in n for n in data["meta"]["notes"]) and data["meta"]["notices_opened"] == 1 and data["meta"]["not_searched"] == 9
    none = ask("search", "zeppelin", "--kind", "advertisement", "--year", "2021", site=SITE)
    assert none["results"] == [] and not none["meta"]["partial"] and any("does not mean there is no concession" in n for n in none["meta"]["notes"])
    # One lost document is named. A second and third mean the site is in trouble.
    down = customs.nzfetch.FetchError("timed out")
    lost = ask("search", "kegs", site={**SITE, ADDRESS["advert-33-2021"]: down})
    assert lost["meta"]["partial"] and any("advertisement 2021/33 (did not download)" in n for n in lost["meta"]["notes"])
    assert lost["meta"]["notices_opened"] == 9 and lost["meta"]["not_searched"] == 1
    assert ADDRESS["advert-33-2021"] in str(lost["meta"]["notes"])
    ask("search", "kegs", site={**SITE, **{ADDRESS[n]: down for n in ("advert-33-2021", "approval-49-2020", "approval-34-2020")}}, code=5)

    for args in (("read", customs.SITE + "/media/abc/other.pdf"), ("read", "https://example.invalid/media/a/b.pdf"), ("read", "34"), ("search",),
                 ("search", "&&"), ("search", "--item", "84.1"), ("search", "--item", "abc"), ("search", "x", "--notices", "41"), ("search", "x", "--kind", "decline"),
                 ("list", "--year", "1999"), ("list", "--year", "2024"), ("list", "--limit", "0"), ()):
        ask(*args, site=SITE, code=2)
    return sum(check_failures(*args, site=SITE, url=url) for args, url in (
        (("list",), cli.LIST), (("list",), API), (("read", ADDRESS["advert-34-2026"]), ADDRESS["advert-34-2026"])))


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
