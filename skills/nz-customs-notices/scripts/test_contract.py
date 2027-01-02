#!/usr/bin/env python3
"""Offline checks of the two channels, the archive, single items and errors."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
import customs
from contract_test import audit_skill
from fake_site import ask, check_failures, read


def api(parent: int, number: int = 1) -> str:
    return f"{customs.SITE}/api/news/items?parentId={parent}&pageNumber={number}&pageSize=100&sortAscending=true&sortBy=Recent"


NOTICES, MEDIA = json.loads(read("notices.json")), json.loads(read("media.json"))
RELEASE = cli.MEDIA + "/customs-seizes-135-kilograms-of-cocaine-at-the-port-of-tauranga"
NOTICE = cli.NOTICES + "/new-excise-and-excise-equivalent-duty-rates-for-tobacco-products-from-1-january-2027"
YEAR = cli.ARCHIVE + "/important-notices-archive-2025"
SITE = {cli.NOTICES: read("notices.html"), cli.MEDIA: read("media.html"), YEAR: read("archive.html"),
        api(21341): read("notices.json"), api(20002): read("media.json"), RELEASE: read("release.html"), NOTICE: read("notice.html")}


def with_items(rows: list, total: int | None = None) -> dict:
    """The media list with other items, over as many pages as they need."""
    total = len(rows) if total is None else total
    pages = {api(20002, n + 1): json.dumps({**MEDIA, "pageNumber": n + 1, "totalResults": total, "results": rows[n * 100:n * 100 + 100]}).encode()
             for n in range(max(1, -(-total // 100)))}
    return {**SITE, **pages}


def check_fixtures() -> int:
    data = ask("media", "tauranga", "cocaine", site=SITE)
    first = data["results"][0]
    assert (first["id"], first["published"], first["url"]) == (22093, "2026-11-19", RELEASE)
    assert first["channel"] == "media release" and "estimated street value of over NZ$47 million" in first["summary"]
    assert data["meta"]["total"] == 5 and data["meta"]["latest_data"] == "2026-11-19" and "Only titles" in data["meta"]["notes"][0]
    assert len(ask("media", "seiz", "--since", "2026-06-10", "--until", "2026-11-19", site=SITE)["results"]) == 2
    old = ask("media", "pillows", site=SITE)
    assert old["results"][0]["published"] == "2020-02-05" and any("not the day they were issued" in n for n in old["meta"]["notes"])
    levy = ask("notices", "levy", site=SITE)["results"]
    assert [r["published"] for r in levy] == ["2026-11-17", "2026-10-13"] and levy[0]["channel"] == "important notice"
    assert ask("notices", "--limit", "2", site=SITE)["meta"]["truncated"]
    empty = ask("media", "pineapple", site=SITE)
    assert empty["results"] == [] and empty["meta"]["total"] == 0 and "does not show" in empty["meta"]["notes"][-1]

    # Every page is read. A short or repeated page is said, never passed off as the whole list.
    many = [{**MEDIA["results"][0], "id": n, "title": f"Release {n}"} for n in range(230)]
    assert ask("media", "--limit", "500", site=with_items(many))["meta"]["returned"] == 230
    assert ask("media", "229", site=with_items(many))["meta"]["total"] == 1
    doubled = ask("media", site=with_items([*many[:99], many[0]]))["meta"]
    assert doubled["partial"] and "99 different ones" in doubled["notes"][0]
    ask("media", site=with_items(many[:150], 230), code=6)
    ask("media", site=with_items([]), code=6)
    # One odd item is named, or kept without a date, and the rest still come back.
    odd = ask("media", site=with_items([*MEDIA["results"], {**many[0], "title": None}, {**many[1], "publishDate": "soon"}]))
    assert odd["meta"]["skipped"] == 1 and odd["meta"]["partial"] and odd["meta"]["returned"] == 7
    assert any(r["published"] is None for r in odd["results"]) and "no readable date" in odd["meta"]["notes"][0]

    # A new year starts with an empty notices page: that is a true empty answer.
    fresh = {**SITE, api(21341): json.dumps({**NOTICES, "totalResults": 0, "results": []}).encode()}
    january = ask("notices", site=fresh)
    assert january["results"] == [] and "new year starts" in january["meta"]["notes"][-1]

    # An error alongside a zero count, or no usable items despite a positive count, is not a blank year.
    for changes in ({"error": "temporarily unavailable"}, {"totalResults": 1}, {"totalResults": -1}):
        body = {**NOTICES, "results": [], "totalResults": 0, **changes}
        ask("notices", site={**SITE, api(21341): json.dumps(body).encode()}, code=6)
    ask("media", site=with_items([{**many[0], "title": None}]), code=6)
    # Different links remain searchable when IDs are missing or malformed.
    absent = [{**item, "id": None, "description": None} for item in MEDIA["results"][:2]]
    absent.append({**MEDIA["results"][2], "id": []})
    assert len(ask("media", site=with_items(absent))["results"]) == 3
    odd_date = with_items([{**many[0], "publishDate": None}])
    assert ask("media", "--since", "2026-09-27", site=odd_date)["meta"]["partial"]
    blank = SITE[YEAR].replace(b"New Customs goods management levies", b"")
    blank = blank[:blank.index(b"<p>New regulations")] + blank[blank.index(b"</p>", blank.index(b"<p>New regulations")) + 4:]
    past = ask("notices", "--year", "2025", site={**SITE, YEAR: blank})
    assert past["meta"]["partial"] and past["meta"]["skipped"] == 1 and len(past["results"]) == 3

    past = ask("notices", "tobacco", "--year", "2025", site=SITE)
    row, = past["results"]
    assert row["published"] is None and row["published_year"] == 2025 and row["url"].startswith(YEAR + "/")
    assert past["meta"]["published_items"] == 4 and past["meta"]["latest_data"] == "2025"

    item, = ask("read", RELEASE, site=SITE)["results"]
    assert item["published"] == "2026-11-19" and item["published_printed"] == "12.00pm 19 November 2026"
    assert "arriving in Tauranga on 12 November 2026" in item["text"] and "x-rayed" in item["text"]
    notice, = ask("read", NOTICE.removeprefix(customs.SITE), site=SITE)["results"]
    assert "Manufactured cigarettes | not exceeding in weight 0.8 kg actual tobacco content per 1,000 cigarettes | " \
           "$1,309.71 per 1,000 cigarettes | $1,358.33 per 1,000 cigarettes" in notice["text"]
    assert any(link["url"].endswith(".pdf") for link in notice["links"])
    # A notice that keeps its text in collapsible parts comes back whole, each part under its label.
    whole = SITE[NOTICE].decode()
    cut = whole.rindex("</div>", 0, whole.index("</main>"))
    cut = next(at for at in range(whole.index('id="main-content"'), cut) if whole[at] == ">") + 1
    part = '<details><summary><span class="accordion__label">What is an ATV?</span></summary><div class="accordion__content"><p>Tyres under 4011.90. <a href="/media/a/ruling.pdf">Ruling</a></p></div></details>'
    parts, = ask("read", NOTICE, site={**SITE, NOTICE: (whole[:cut] + part + whole[cut:]).encode()})["results"]
    assert "What is an ATV?\nTyres under 4011.90." in parts["text"] and "Manufactured cigarettes" in parts["text"]
    assert any(link["url"].endswith("/media/a/ruling.pdf") for link in parts["links"])
    # An old date or a miss on the current page points to the archive.
    with patch.object(customs, "nz_now", lambda: customs.datetime(2027, 1, 20, tzinfo=customs.NZ)):
        for args in (("--until", "2026-01-01"), ("pineapple",), ("--since", "2026-06-01")):
            assert any("Use --year" in n for n in ask("notices", *args, site=SITE)["meta"]["notes"]), args
    undated = ask("read", RELEASE, site={**SITE, RELEASE: SITE[RELEASE].replace(b"<p>12.00pm 19 November 2026</p>", b"")})
    assert undated["results"][0]["published"] is None and undated["meta"]["latest_data"] == "2026-11-19" and undated["meta"]["notes"]

    missing = customs.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    ask("read", RELEASE, site={**SITE, RELEASE: missing}, code=2)
    with patch.object(customs, "nz_now", lambda: customs.datetime(2027, 1, 2, tzinfo=customs.NZ)):
        no_year = {**SITE, cli.ARCHIVE + "/important-notices-archive-2026": missing}
        assert "current notices" in ask("notices", "--year", "2026", site=no_year, code=2)["error"]["message"]
    with patch.object(customs, "nz_now", lambda: customs.datetime(2026, 12, 30, tzinfo=customs.NZ)):
        ask("notices", "--year", "2026", site={**SITE, cli.ARCHIVE + "/important-notices-archive-2026": missing}, code=2)
        ask("notices", "--year", "2027", site=SITE, code=2)
    for args in (("read", "https://example.invalid/about-us/news/media-releases/x"), ("read", cli.MEDIA), ("read", "/business/excise"),
                 ("read", "/about-us/news/media-releases/../../../x"), ("media", "--since", "2026-02-30"), ("media", ""),
                 ("media", "--since", "2026-12-01", "--until", "2026-01-01"), ("notices", "--year", "2025", "--since", "2025-06-01"),
                 ("notices", "--year", "1999"), ("notices", "--limit", "none"), ()):
        ask(*args, site=SITE, code=2)
    ask("media", site={**SITE, cli.MEDIA: SITE[cli.MEDIA].replace(b"data-parent-id", b"data-list")}, code=6)
    ask("media", site={**SITE, api(20002): b'{"error": "x"}'}, code=6)
    return sum(check_failures(*args, site=SITE, url=url) for args, url in (
        (("media",), cli.MEDIA), (("media",), api(20002)), (("notices", "--year", "2025"), YEAR), (("read", RELEASE), RELEASE)))


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
