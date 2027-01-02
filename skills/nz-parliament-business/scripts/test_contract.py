#!/usr/bin/env python3
"""Offline checks of the Order Paper columns, archives by date, progress records and failures."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli  # noqa: E402
import order_paper  # noqa: E402
from checks import check_failures, contract, fixture, invoke  # noqa: E402

ROWS = json.loads(fixture("order-paper-rows.json"))
PAPERS, STATEMENTS, PROGRESS = (cli.BASE + cli.KINDS[kind][0] for kind in ("order-paper", "statement", "progress"))
PAPER = PAPERS + "/document/OrderPaper_20260923/final-order-paper-for-wednesday-23-september-2026"
FILE = "https://www.parliament.nz/resource/en-NZ/OrderPaper_20260923/1e66f3cd52c157fe7af691dca0d088e960a561be"
STATEMENT = STATEMENTS + "document/54NZPBusiness202609171/business-statement-for-thursday-17-september-2026"
RECORD = PROGRESS + "daily-progress-for-wednesday-23-september-2026/"
RECORD_22 = PROGRESS + "daily-progress-for-tuesday-22-september-2026/"
SITE = {PAPERS: fixture("order-papers.html"), PAPER: fixture("order-paper.html"), FILE: b"rows",
        STATEMENTS: fixture("statements.html"), STATEMENT: fixture("statement.html"),
        PROGRESS: fixture("progress-list.html"), RECORD_22: fixture("progress.html"), RECORD: fixture("progress.html")}


def rows(*names, edit=None):
    out = [row for name in names for row in json.loads(json.dumps(ROWS[name]))]
    if edit:
        edit(out)
    return lambda _: out


def tiny_pdf() -> bytes:
    """Two words set apart by a gap and two printed letter by letter, to check the real PDF reader."""
    body = b"BT /F1 10 Tf 72 700 Td (No 213) Tj 189.6 0 Td (Stage) Tj ET"
    parts = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
             b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
             b"<</Length %d>>stream\n%s\nendstream" % (len(body), body),
             b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding/FirstChar 32/LastChar 122/Widths["
             + b"500 " * 91 + b"]>>"]
    out, at = b"%PDF-1.4\n", []
    for number, part in enumerate(parts, 1):
        at.append(len(out))
        out += b"%d 0 obj%s\nendobj\n" % (number, part)
    table = b"".join(b"%010d 00000 n \n" % offset for offset in at)
    return out + b"xref\n0 6\n0000000000 65535 f \n" + table + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % len(out)


def archive(kind, count):
    """A synthetic archive of *count* documents, two days apart, newest on 23 September 2026."""
    from datetime import date, timedelta
    size, pages = 10, {}
    for first in range(0, count, size):
        dates = [date(2026, 9, 23) - timedelta(days=2 * n) for n in range(first, min(first + size, count))]
        items = "".join(f'<tr><td><a href="/en/pb/daily-progress-in-the-house/daily-progress-{d:%Y%m%d}/">Daily progress for '
                        f'{d:%A}, {d.day} {d:%B %Y}</a></td><td>{d.day} {d:%B %Y}</td></tr>' for d in dates)
        page = first // size + 1
        pages[PROGRESS + (f"?page={page}" if page > 1 else "")] = (
            f'<html><body><p>Displaying {first + 1} - {first + len(dates)} of {count}</p>'
            f'<table class="table--list">{items}</table></body></html>').encode()
    return pages


def check_agenda():
    with patch("order_paper.lines", rows("2026-09-23", "2026-09-01")):
        data = invoke(0, SITE, "agenda")
        meta, orders = data["meta"], data["results"]
        assert meta["order_paper_no"] == "213" and meta["sitting_hours"] == "Sitting hours 2pm to 10pm"
        assert meta["sitting_date"] == meta["latest_data"] == "2026-09-23" and not meta["is_today"]
        assert "do not present it as today" in meta["warning"] and "no planned meetings" in meta["house_notice"]
        assert meta["order_of_business"][-1] == "Government orders of the day" and len(meta["symbols"]) == 4
        assert meta["source_url"] == FILE and not meta["truncated"] and meta["total"] == len(orders) == 12
        motion = orders[0]
        assert motion["order"] == "1-2" and motion["title"] == "Government notice of motion No 2" and motion["bill_no"] is None
        assert motion["debate_time"] == "6 x 10 m speeches (Business Committee determination – 16 September 2026)"
        assert motion["details"][-2:] == ["Report of the Standing Orders Committee presented 21 September 2026",
                                          "Government response due 15 December 2026"]
        waiting = [o for o in orders if not o["available_for_debate"]]
        assert len(waiting) == 5 and all(o["order"] is None and o["bill_no"] for o in waiting)
        assert waiting[-1]["title"] == ("Broadcasting (Disestablishment of Broadcasting Standards Authority) Amendment Bill")
        member = invoke(0, SITE, "agenda", "--find", "termination")["results"][0]
        assert member == dict(
            section="Members’ orders of the day", section_note=None, order="1",
            title="Employment Relations (Termination of Employment by Agreement) Amendment Bill", in_charge="Laura McClure",
            stage="Interrupted debate on second reading †", bill_no="95-2", debate_time="11 x 10 m speeches remaining",
            available_for_debate=True, details=["Debate interrupted 5 August 2026"])
        assert len(invoke(0, SITE, "agenda", "--find", "242-2")["results"]) == 1
        extended = invoke(0, SITE, "agenda", "--section", "extended")["results"]
        assert len(extended) == 2 and extended[0]["stage"] == "Second reading, committee stage, third reading"
        assert extended[0]["section_note"].startswith("Wednesday, 2 September 2026 (effective from 9 am")
        short = invoke(0, SITE, "agenda", "--limit", "2")
        assert short["meta"]["truncated"] and short["meta"]["total"] == 12 and len(short["results"]) == 2
        none = invoke(0, SITE, "agenda", "--find", "unicorn")
        assert none["results"] == [] and "12 orders were searched" in none["meta"]["notice"]
        assert "warning" not in invoke(0, SITE, "agenda", "--date", "2026-09-23")["meta"]
        with patch.object(cli, "today", lambda: "2026-09-23"):
            now = invoke(0, SITE, "agenda", "--date", "today")["meta"]
            assert now["is_today"] and "warning" not in now
        wrong = SITE | {PAPER: fixture("order-paper.html").replace(b"/resource/", b"/other/")}
        invoke(6, wrong, "agenda")
    # Three bills under one order number become three records.
    grouped = rows("2026-09-23", "2026-03-03")(None)
    at = next(i for i, r in enumerate(grouped) if r[0] == 6)
    moved = grouped[:at] + grouped[-13:] + grouped[at:-13]
    with patch("order_paper.lines", lambda _: moved):
        bills = invoke(0, SITE, "agenda", "--find", "Regulatory Systems Amendment")["results"]
        assert [(b["order"], b["bill_no"]) for b in bills[:3]] == [("16-18", "116-2"), ("16-18", "115-2"), ("16-18", "117-2")]
        assert bills[2]["in_charge"] == "Hon Paul Goldsmith" and len(bills) == 4

    def odd(out):
        next(r for r in out if r[1][0][2] == "47")[1][0][2] = "4?"
    with patch("order_paper.lines", rows("2026-09-23", edit=odd)):
        partial = invoke(0, SITE, "agenda")
        assert partial["meta"]["partial"] and "KiwiSaver" in partial["meta"]["skipped"][0] and len(partial["results"]) == 9
        invoke(6, SITE, "agenda", "--find", "kiwisaver")

    def renamed(out):
        for row in out:
            for word in row[1]:
                word[2] = word[2].replace("Times", "Minutes")

    def other_day(out):
        out[3][1][1][2] = "22"
    for edit in (renamed, other_day, lambda out: out.clear()):
        with patch("order_paper.lines", rows("2026-09-23", edit=edit)):
            invoke(6, SITE, "agenda")
    invoke(6, SITE | {FILE: b"not a PDF"}, "agenda")
    (page, words, y, size), = order_paper.lines(tiny_pdf())
    assert [w[2] for w in words] == ["No", "213", "Stage"] and round(words[2][0], 1) == 261.6 and (page, y, size) == (1, 700, 10)


def check_records():
    data = invoke(0, SITE, "upcoming")
    row, = data["results"]
    assert row["date"] == "2026-09-17" and row["speaker"] == "Hon Louise Upston, Leader of the House"
    assert row["statement"][0].startswith("Next week, the House will consider the final stages of the Planning Bill")
    assert len(row["statement"]) == 2 and "week after that date" in data["meta"]["warning"]
    blank = SITE | {STATEMENT: b'<html><body><div class="body-text body-text--pub"><p>Leader of the House, made the following statement</p></div></body></html>'}
    invoke(6, blank, "upcoming")

    data = invoke(0, SITE, "progress", "--date", "2026-09-22")
    heads = [s["heading"] for s in data["results"]]
    assert heads[1] == "Introduction of bills" and heads[-1] == "Adjournment" and len(heads) == 11
    business = data["results"][4]
    assert business["entries"][-2] == "- - the Agricultural Compounds and Veterinary Medicines Amendment Bill; and"
    assert data["results"][5]["entries"][0] == "The Planning Bill was read a third time."
    assert data["results"][5]["bills"][0]["title"] == "Planning Bill" and data["meta"]["updated"] == "2026-09-22"
    empty = invoke(0, SITE, "progress", "--date", "2026-09-20")
    assert empty["results"] == [] and empty["meta"]["next_after"] == "2026-09-22" and empty["meta"]["last_before"] == "2026-09-15"
    later = invoke(0, SITE, "progress", "--date", "2026-12-30")
    assert later["results"] == [] and later["meta"]["last_before"] == "2026-09-23" and "next_after" not in later["meta"]
    invoke(6, SITE | {RECORD: b"<html><body><div class='body-text'><h3>Oral questions</h3></div></body></html>"}, "progress")
    hidden = SITE | {PROGRESS: fixture("progress-list.html").replace(b"22 September 2026", b"22 Sept", 1).replace(b"22&nbsp;", b"&nbsp;")}
    assert invoke(0, hidden, "sittings")["meta"]["partial"]
    invoke(6, hidden, "progress", "--date", "2026-09-22")


def check_archive():
    pages = archive("progress", 95)
    for wanted, after, before in (("2026-09-22", "2026-09-23", "2026-09-21"), ("2026-06-10", "2026-06-11", "2026-06-09"),
                                  ("2026-09-04", "2026-09-05", "2026-09-03"), ("2020-01-01", "2026-03-19", None)):
        meta = invoke(0, pages, "progress", "--date", wanted)["meta"]
        assert (meta.get("next_after"), meta.get("last_before")) == (after, before), (wanted, meta)
    target = PROGRESS + "daily-progress-20260611/"
    assert invoke(0, pages | {target: fixture("progress.html")}, "progress", "--date", "2026-06-11")["meta"]["source_url"] == target
    second = invoke(0, pages, "sittings", "--page", "2")
    assert len(second["results"]) == 10 and second["meta"]["next_page"] == 3 and second["meta"]["pages"] == 10
    last = invoke(0, pages, "sittings", "--page", "10")
    assert len(last["results"]) == 5 and last["meta"]["next_page"] is None
    invoke(2, pages, "sittings", "--page", "11")
    invoke(6, {PROGRESS: pages[PROGRESS].replace(b"1 - 10 of", b"1 - 9 of")}, "sittings")
    invoke(6, {PROGRESS: pages[PROGRESS][:-30]}, "sittings")


def offline():
    regression()
    check_agenda()
    check_records()
    check_archive()
    for bad in (("agenda", "--date", "23/09/2026"), ("agenda", "--date", "2026-02-30"), ("agenda", "--section", "lords"),
                ("agenda", "--limit", "0"), ("sittings", "--page", "0"), ("sittings", "--type", "votes")):
        invoke(2, {}, *bad)
    for command in ("agenda", "upcoming", "progress", "sittings"):
        check_failures(command)


def regression():
    versions = SITE[PAPERS].replace(b"22 September 2026", b"23 September 2026")
    versions = versions.replace(b"Final Order Paper for Wednesday", b"Draft Order Paper for Wednesday")
    with patch("source.nzfetch.fetch_bytes", return_value=(versions, "text/html", PAPERS)):
        newest, _ = cli.find("order-paper", None)
        assert len(newest) == 2 and "Final" in newest[1]["title"]
    wrong = b"<h1>Tuesday, 21 April 2026</h1>"
    for command, url in (("upcoming", STATEMENT), ("progress", RECORD)):
        invoke(6, SITE | {url: SITE[url].replace(b"<body>", b"<body>" + wrong, 1)}, command)
    unordered = SITE[PROGRESS].replace(b"23 September 2026", b"13 September 2026")
    invoke(6, SITE | {PROGRESS: unordered}, "progress")
    empty = {PROGRESS: b'<html><body>Displaying 0 - 0 of 0<table class="table--list"></table></body></html>'}
    for command in ("progress", "sittings"):
        data = invoke(0, empty, command)
        assert not data["results"] and data["meta"]["source_url"] == PROGRESS
    broken = SITE[PROGRESS].replace(b"22 September 2026", b"22 Sept")
    assert invoke(0, SITE | {PROGRESS: broken}, "sittings")["meta"]["partial"]
    invoke(6, SITE | {PROGRESS: broken}, "progress", "--date", "2026-09-22")


if __name__ == "__main__":
    raise SystemExit(contract(offline))
