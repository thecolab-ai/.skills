#!/usr/bin/env python3
"""Offline tests over trimmed calendar, event and document-library answers."""
import copy
import json
import sys
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import cli
from common import nzfetch

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
from contract_test import run_contract_test  # noqa: E402

DATA = json.loads((SKILL / "tests/fixtures/council.json").read_text(encoding="utf-8"))
GONE = nzfetch.FetchError("HTTP 404")
GONE.status = 404
ARTICLE = next(a for a in DATA["articles"] if "Council workshop" in a)


def run(*argv, answer=None, final=None):
    asked = []

    def reply(url, **_):
        asked.append(url)
        body = answer(url) if callable(answer) else answer
        if isinstance(body, Exception):
            raise body
        return body.encode() if isinstance(body, str) else body, "text/html", final or url

    with patch.object(nzfetch, "fetch_bytes", side_effect=reply):
        data = cli.run([*argv, "--json"])
    data["asked"] = asked
    return data


def calendar(articles, more=False):
    return "<html>/events-and-meetings/ Archive - Calendar" + "".join(articles) + ("pagination__next" if more else "") + "</html>"


def made(number, day=10, title="Council workshop"):
    return (ARTICLE.replace("Council workshop", title).replace("10th December", f"{day}th December")
            .replace('href="/your-region/events-and-meetings/council', f'href="/your-region/events-and-meetings/e{number}-council', 1))


def pages(order, hide=()):
    """A calendar whose first read order hides entries that an overlapping page shows."""
    def answer(url):
        start = int(parse_qs(urlsplit(url).query)["start"][0])
        source = order if start % 10 == 0 else order[:start] + list(hide) + order[start:]
        return calendar([made(n) for n in source[start:start + 10]], start + 10 < len(order))
    return answer


def listing():
    data = run("meetings", "--month", "2026-12", answer=calendar(DATA["articles"]))
    rows = {r["title"]: r for r in data["results"]}
    assert not any("Water Walk" in t for t in rows) and len(rows) == 5
    assert rows["Council meeting"]["starts"] == "2026-12-17T09:30:00+13:00" and rows["Council meeting"]["kind"] == "meeting"
    # 1:00PM once came out as 22:00.
    assert rows["CANCELLED: Civil Defence Emergency Management Group meeting"]["starts"] == "2026-12-08T13:00:00+13:00"
    assert rows["CANCELLED Wellington Regional Leadership Committee meeting"]["cancelled"] is True
    assert rows["Environment and Climate Committee workshop"]["kind"] == "workshop"
    assert data["meta"]["complete"] and "archive/2026/12/" in data["asked"][0]
    assert len(run("meetings", "--month", "2026-12", "--committee", "CDEM", answer=calendar(DATA["articles"]))["results"]) == 1
    only = run("meetings", "--kind", "workshop", "--limit", "1", answer=calendar(DATA["articles"]))
    assert len(only["results"]) == 1 and not only["meta"]["complete"] and "raise --limit" in only["meta"]["note"]
    for answer in (calendar([]), calendar(DATA["articles"])):
        none = run("meetings", "--committee", "nothing", answer=answer)
        assert "error" not in none and none["results"] == [] and none["meta"]["complete"]
    winter = made(1).replace("10th December 2026", "10th July 2027")
    assert run("meetings", answer=calendar([winter]))["results"][0]["starts"].endswith("+12:00")
    untimed = made(1).replace("9:30AM", "")
    row, = run("meetings", answer=calendar([untimed]))["results"]
    assert row["starts"] is None and row["date"] == "2026-12-10"


def paging():
    data = run("meetings", "--limit", "100", answer=pages(list(range(23))))
    assert len(data["results"]) == 23 and data["meta"]["complete"] and len(data["asked"]) == 3
    # Entry 9 repeats at the top of page two and hides entry 99, which an overlapping page shows.
    order = [*range(10), 9, *range(11, 15)]
    data = run("meetings", "--limit", "100", answer=pages(order, hide=[99]))
    assert len(data["results"]) == 15 and data["meta"]["possibly_hidden"] == 0 and data["meta"]["complete"]
    data = run("meetings", "--limit", "100", answer=pages(order))
    assert data["meta"]["possibly_hidden"] == 1 and not data["meta"]["complete"] and "hidden" in data["meta"]["note"]
    endless = run("meetings", "--committee", "nothing", answer=pages(list(range(500))))
    assert len(endless["asked"]) == cli.MAX_PAGES and not endless["meta"]["complete"] and "--month" in endless["meta"]["note"]


def one_event():
    data = run("meeting", "council-meeting-38", answer=DATA["event"])
    row, = data["results"]
    assert row["starts"] == "2026-12-17T09:30:00+13:00" and [d["published"] for d in row["documents"]] == ["2026-12-14", "2026-12-16"]
    assert row["documents"][0]["file"] == "PDF 7.7 MB" and "youtube.com" in row["video_or_online_links"][0]["url"]
    assert data["meta"]["latest_data"] == "2026-12-09T09:44:00+13:00" and data["meta"]["complete"]
    broken = run("meeting", "council-meeting-38", answer=DATA["event"].replace("btn-download", "btn-other", 1))
    assert broken["meta"]["documents_unread"] == 1 and not broken["meta"]["complete"]
    bare = run("meeting", "council-meeting-38", answer=DATA["event"].split('<p><div class="document-link">')[0] + "<aside></html>")
    assert bare["results"][0]["documents"] == [] and "no documents" in bare["meta"]["note"]


def library():
    answer = json.dumps(DATA["library"])
    data = run("documents", "--type", "minutes", answer=answer)
    assert len(data["results"]) == 6 and data["meta"]["latest_data"] == "2026-12-10" and data["meta"]["complete"]
    assert "categories%5B%5D=Minutes" in data["asked"][0]
    # A real mis-filed record: finance minutes whose attachment is the emergency committee's.
    odd, = run("documents", "--type", "minutes", "--meeting-date", "2026-12-01", answer=answer)["results"]
    assert odd["minutes_status"] == "unconfirmed" and "2026-09-22" in odd["check"]
    assert run("documents", "--type", "minutes", "--meeting-date", "2026-09-22", answer=answer)["results"] == [odd]
    transport = run("documents", "--type", "minutes", "--committee", "public transport", answer=answer)["results"]
    # "Public minutes of the Regional Transport Committee" is not the Public Transport Committee.
    assert [r["meeting_date"] for r in transport] == ["2026-10-15"]
    assert len(run("documents", "--type", "minutes", "--committee", "FRAC", answer=answer)["results"]) == 2
    bad = copy.deepcopy(DATA["library"])
    bad["results"][2]["dateString"] = "soon"
    partial = run("documents", "--type", "minutes", answer=json.dumps(bad))
    assert len(partial["results"]) == 5 and partial["meta"]["skipped_count"] == 1 and not partial["meta"]["complete"]
    none = run("documents", "--type", "agenda", answer='{"results": [], "meta": {"count": 0}}')
    assert "error" not in none and none["results"] == [] and none["meta"]["complete"]
    cut = copy.deepcopy(DATA["library"])
    cut["meta"]["count"] = 60
    for body in (json.dumps(cut), '{"results": [], "meta": {"count": 5}}', "[]", "<html>"):
        assert run("documents", "--type", "minutes", answer=body)["error"]["code"] == 6
    assert run("documents", "--type", "minutes", "--from", "2026-12-11", answer=answer)["error"]["code"] == 6


def long_library():
    """150 documents behind a 100-document window, several sharing each date."""
    template = DATA["library"]["results"][0]
    every = [dict(template, url=f"/document/{n}/x/", dateString=f"Published {28 - n % 28:02d} {'Dec Nov Oct Sep'.split()[n // 28]} 2026")
             for n in range(112)] + [dict(template, url=f"/document/{n}/x/", dateString="Published 01 Aug 2026") for n in range(112, 150)]
    order = sorted(every, key=lambda r: cli.datetime.strptime(r["dateString"], "Published %d %b %Y"), reverse=True)

    def answer(url):
        upper = parse_qs(urlsplit(url).query).get("dateTo", ["2100-01-01"])[0]
        left = [r for r in order if cli.library.document(r)["published"] <= upper]
        return json.dumps({"results": left[:100], "meta": {"count": len(left)}})

    data = run("documents", "--type", "minutes", "--limit", "200", answer=answer)
    assert len(data["results"]) == 150 and data["meta"]["complete"] and len(data["asked"]) == 2
    some = run("documents", "--type", "minutes", "--limit", "5", answer=answer)
    assert len(some["results"]) == 5 and not some["meta"]["complete"] and some["meta"]["documents_in_search"] == 150


def failures():
    page = calendar(DATA["articles"])
    for argv in (("meetings", "--month", "2026-13"), ("meetings", "--kind", "party"), ("meetings", "--committee", " "), ("meetings", "--committee", "the"),
                 ("meetings", "--past", "--month", "2026-12"), ("meetings", "--limit", "0"), ("meeting", "https://example.org/x"),
                 ("documents",), ("documents", "--type", "report"), ("documents", "--type", "minutes", "--from", "2026-13-01"),
                 ("documents", "--type", "minutes", "--from", "2026-12-02", "--to", "2026-12-01"), ()):
        assert run(*argv, answer=page)["error"]["code"] == 2, argv
    for body in ("<html></html>", page[:-7], page.replace('sr-only">', 'x">'), calendar(DATA["articles"], more=True)):
        assert run("meetings", answer=body)["error"]["code"] == 6
    odd = run("meetings", answer=page.replace('sr-only">Thursday 17th December 2026', 'sr-only">Soon'))
    assert len(odd["results"]) == 4 and odd["meta"]["skipped_count"] == 1 and not odd["meta"]["complete"]
    assert run("meetings", "--month", "2026-11", answer=page)["error"]["code"] == 6
    assert run("meetings", answer=page, final="https://www.gw.govt.nz/")["error"]["code"] == 6
    assert run("meeting", "gone", answer=GONE)["error"]["code"] == 6
    for exc, code in ((nzfetch.Blocked("block"), 4), (nzfetch.FetchError("timeout"), 5)):
        assert run("meetings", answer=exc)["error"]["code"] == code


def regression():
    for body in ('{"results": [], "meta": {"count": 0}, "error": "offline"}',
                 '{"results": [], "meta": {"count": -1}}', nzfetch.WrongPage("HTTP 206"), nzfetch.UnexpectedReply("HTTP 400")):
        assert run("documents", "--type", "minutes", answer=body)["error"]["code"] == 6
    wrong = '<html><title>Maintenance</title><a href="/events-and-meetings/">Calendar</a></html>'
    assert run("meetings", answer=wrong)["error"]["code"] == 6
    bad = copy.deepcopy(DATA["library"])
    bad["results"][0]["title"] = None
    bad["results"][1]["url"] = ""
    meta = run("documents", "--type", "minutes", answer=json.dumps(bad))["meta"]
    assert meta["skipped_count"] == 2 and not meta["complete"]
    repeated = copy.deepcopy(DATA["library"])
    repeated["results"][0] = repeated["results"][1]
    assert not run("documents", "--type", "minutes", answer=json.dumps(repeated))["meta"]["complete"]
    event = DATA["event"].replace("14 Dec 2026", "44 Dec 2026")
    data = run("meeting", "council-meeting-38", answer=event)
    assert not data["meta"]["complete"] and len(data["results"][0]["documents"]) == 2
    assert data["results"][0]["documents"][0]["published"] is None
    bad = DATA["event"].replace("btn-download", "x")
    missing = run("meeting", "council-meeting-38", answer=bad)
    assert "unreadable" in missing["meta"]["note"]
    assert run("meetings", "--month", "", answer=calendar([]))["error"]["code"] == 2
    assert run("documents", "--type", "minutes", "--from", "", answer=json.dumps(DATA["library"]))["error"]["code"] == 2
    assert run("meeting", "council-meeting-38", answer=DATA["event"].replace("December 9, 2026", "December 49, 2026"))["meta"]["page_updated"] is None


if __name__ == "__main__":
    regression()
    listing()
    paging()
    one_event()
    library()
    long_library()
    failures()
    raise SystemExit(run_contract_test(SKILL))
