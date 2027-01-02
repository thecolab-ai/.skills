#!/usr/bin/env python3
"""Deterministic checks of the feeds, listing, sitemap, page and ministerial advice readers."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402
from offline import ask, check_failures, saved  # noqa: E402

NEWS, PUBS, RELEASES = cli.STREAMS.values()
TABLE = cli.URL + "/advice-to-the-minister-of-health-april-2026"
FILES = cli.URL + "/advice-to-the-minister-of-health-october-2024"
MENTAL = cli.URL + "/advice-to-the-minister-for-mental-health-hon-matt-doocey-april-2026"
SAND = cli.URL + "/asbestos-in-sand-products"
PAGES = [(TABLE, "2026-07-27T04:13Z"), (FILES, "2024-12-18T00:00Z"), (MENTAL, "2026-06-19T00:00Z"), (SAND, "2026-04-15T22:00Z"),
         (cli.BASE + "/publications/a-place-to-grow-old-securing-the-future-of-aged-care", "2026-09-22T23:27Z"),
         (cli.BASE + "/news/aged-care-ministerial-advisory-group-media-release", "2026-09-14T22:59Z")]
MAP = ('<urlset><url><loc>https://www.health.govt.nz/</loc><changefreq>daily</changefreq></url>'
       + "".join(f"<url><loc>{u}</loc><lastmod>{t}</lastmod><changefreq>never</changefreq></url>" for u, t in
                 PAGES + [(f"{cli.BASE}/publications/filler-report-{i}", "2020-01-01T00:00Z") for i in range(500)])
       + "</urlset>").encode()
SITE = {NEWS: saved("news.xml"), PUBS: saved("publications.xml"), RELEASES: saved("listing.html"), cli.SITEMAP: MAP,
        TABLE: saved("advice_table.html"), FILES: saved("advice_files.html"), SAND: saved("release.html"),
        MENTAL: saved("advice_table.html").replace(b"H2026", b"H1026")}


def check_newest(newest):
    meta = newest["meta"]
    kinds = {x["kind"] for x in newest["results"]}
    assert kinds and kinds <= {"news", "publications", "releases"}
    for kind in {"news", "publications", "releases"} - kinds:
        assert meta["partial"] and any(reason.startswith(kind + ":") and "blocked after" in reason
                                       for reason in meta["skipped_records"]), meta["skipped_records"]
    assert meta["latest_data"] >= ("2026-12-23" if "releases" in kinds else "2026-12-21")


def check_fixtures():
    data = ask(SITE, "recent")
    rows, meta = data["results"], data["meta"]
    assert len(rows) == 10 and meta["latest_data"] == "2026-12-23" and data["asked"] == [NEWS, PUBS, RELEASES]
    assert rows[0]["title"].startswith("Concerns raised by the Psychologists Board") and rows[0]["types"] == ["Ministerial decision-making documents"]
    assert meta["windows"]["releases"]["all_items_on_site"] == 1427 and meta["windows"]["news"]["newest_items_read"] == 3
    strategy = next(x for x in rows if x["title"].startswith("The draft Mental Health"))
    assert strategy["published"] == "2026-12-18" and strategy["feed_date"] == "2026-11-02"  # the feed date is not the issue date
    changed = next(x for x in rows if "illicit market" in x["title"])
    assert (changed["published"], changed["updated"]) == ("2026-10-15", "2026-12-21")
    assert [x["kind"] for x in ask(SITE, "recent", "PEPTIDES", "--kind", "news")["results"]] == ["news"]
    pacific, = ask(SITE, "recent", "Pacific", "--kind", "news")["results"]
    assert pacific["title"].startswith("Health Expectancy") and "Pacific" not in pacific["summary"]
    assert pacific["summary"].endswith(" ...") and len(pacific["summary"]) <= 604
    for term in ("2025", "2024/2025"):
        assert rows[0] in ask(SITE, "recent", term, "--kind", "releases")["results"]
    long = SITE[RELEASES].replace(b"This briefing outlines", b"Intro " * 120 + b"Needle outlines")
    release, = ask({**SITE, RELEASES: long}, "recent", "Needle", "--kind", "releases")["results"]
    assert release["title"] == rows[0]["title"] and "Needle" not in release["summary"]
    none = ask(SITE, "recent", "zebra")
    assert none["results"] == [] and none["meta"]["listed"] == 10 and "does not mean nothing" in none["meta"]["note"]
    assert "No matching records." in ask(SITE, "recent", "zebra", text=True)
    ask(SITE, "recent", "--kind", "tweets", code=2)
    ask(SITE, "recent", "’", code=2)
    # One stream down, one odd item: the rest still answers and the gap is named.
    check_newest(data)
    blocked = cli.r.nzfetch.Blocked("blocked after 1 attempt(s) (HTTP 403)")
    check_newest(ask({**SITE, RELEASES: blocked}, "recent"))
    part = ask({**SITE, PUBS: cli.r.nzfetch.Blocked("challenge")}, "recent")
    assert part["meta"]["partial"] and part["meta"]["skipped_records"][0].startswith("publications:") and len(part["results"]) == 7
    part = ask({**SITE, NEWS: SITE[NEWS].replace(b"21 December 2026", b"soon")}, "recent", "--kind", "news")
    assert len(part["results"]) == 2 and "peptides" in part["meta"]["note"]
    ask({**SITE, NEWS: b"<rss><channel></channel></rss>"}, "recent", "--kind", "news", code=6)
    ask({**SITE, NEWS: b"<rss><chan"}, "recent", "--kind", "news", code=6)
    check_failures(SITE, RELEASES, "recent", "--kind", "releases")

    data = ask(SITE, "search", "aged", "care")
    assert [x["kind"] for x in data["results"]] == ["publications", "news"] and data["meta"]["matches"] == 2
    page = ask(SITE, "search", "filler", "--limit", "100", "--offset", "450")
    assert len(page["results"]) == 50 and page["meta"]["next_offset"] is None and page["meta"]["matches"] == 500
    assert ask(SITE, "search", "filler", "--limit", "7")["meta"]["next_offset"] == 7
    assert ask(SITE, "search", "zebra")["results"] == []
    assert ask(SITE, "search", "are")["results"] == []  # the start of a word, not the middle of "care"
    for words in (("search",), ("search", "x", "--limit", "0"), ("search", "filler", "--offset", "500"), ("search", "a", "--kind", "b")):
        ask(SITE, *words, code=2)
    ask({**SITE, cli.SITEMAP: MAP[:9000]}, "search", "aged", code=6)
    ask({**SITE, cli.SITEMAP: b"<urlset><url><loc>https://www.health.govt.nz/news/a</loc></url></urlset>"}, "search", "aged", code=6)
    ask({**SITE, cli.SITEMAP: cli.r.nzfetch.Blocked("challenge")}, "search", "aged", code=4)

    row = ask(SITE, "show", SAND)["results"][0]
    assert row["published"] == "2026-04-16" and row["oia_response_date"] == "2026-04-13"
    assert row["documents"] == [{"name": "H2026077454 response", "format": "pdf", "size": "8.08 MB",
                                 "url": cli.BASE + "/system/files/2026-04/H2026077454_response_0.pdf"}]
    assert ask(SITE, "show", "information-releases/asbestos-in-sand-products")["results"] == [row]
    odd = ask({**SITE, SAND: SITE[SAND].replace(b"16 April 2026", b"mid April")}, "show", SAND)
    assert odd["results"][0]["published"] is None and odd["meta"]["partial"]
    for bad in ("https://example.invalid/news/a", "/search/node", "news", SAND + "?page=2", "http://user@www.health.govt.nz/news/a/b"):
        ask(SITE, "show", bad, code=2)
    other = SAND.replace("www.health.govt.nz", "www.wgtn.ac.nz")  # the real case is a mesh report held by the university
    away = SITE[SAND].replace(b"/system/files/2026-04/H2026077454_response_0.pdf", other.encode())
    row = ask({**SITE, SAND: away}, "show", SAND)["results"][0]
    assert row["documents"] == [] and row["other_sites"][0]["url"] == other
    assert "on another site" in ask({**SITE, SAND: away}, "show", SAND, text=True)
    gone = cli.r.nzfetch.UnexpectedReply("HTTP 404")
    gone.status = 404
    ask({**SITE, SAND: gone}, "show", SAND, code=2)

    data = ask(SITE, "advice", "--month", "2026-04", "--minister", "health")
    rows = data["results"]
    assert len(rows) == 30 and data["asked"] == [cli.SITEMAP, TABLE] and data["meta"]["full_list"]
    assert rows[1]["withheld"] and rows[1]["reference"] == "H2026077820" and rows[1]["date_sent"] == "2026-04-01"
    assert any(x["documents"] for x in rows) and not any(x["withheld"] and x["documents"] for x in rows)
    assert len(ask(SITE, "advice", "--month", "2026-04")["results"]) == 60
    assert [x["reference"] for x in ask(SITE, "advice", "nitrous", "--month", "2026-04", "--minister", "minister of health")["results"]] == [
        "H2026080750", "H2026081348"]
    assert ask(SITE, "advice", "zebra", "--month", "2026-04")["results"] == []
    old = ask(SITE, "advice", "--month", "2024-10")  # no table: released files only, and it says so
    assert not old["meta"]["full_list"] and "NOT A FULL LIST" in old["meta"]["note"] and all(x["date_sent"] is None for x in old["results"])
    assert [x["is_list_of_all_advice"] for x in old["results"]].count(True) == 1 and len(old["results"]) == 10
    part = ask({**SITE, MENTAL: cli.r.nzfetch.FetchError("timed out")}, "advice", "--month", "2026-04")
    assert part["meta"]["partial"] and len(part["results"]) == 30 and not part["meta"]["full_list"]
    part = ask({**SITE, TABLE: SITE[TABLE].replace(b"8/04/2026", b"08 April", 1)}, "advice", "--month", "2026-04", "--minister", "health")
    assert len(part["results"]) == 29 and "08 April" in part["meta"]["skipped_records"][0]
    # A minister whose register was never published for the month is named, and the answer is not a full list.
    more = b"".join(b"<url><loc>" + (cli.URL + "/advice-to-the-" + n).encode() + b"</loc></url>" for n in
                    ("minister-of-health-july-2026", "associate-minister-of-health-hon-old-hand-july-2023",
                     "minister-for-mental-health-hon-matt-doocey-may-2026"))
    may = cli.URL + "/advice-to-the-minister-for-mental-health-hon-matt-doocey-may-2026"
    gap = {**SITE, may: SITE[MENTAL], cli.SITEMAP: MAP.replace(b"</urlset>", more + b"</urlset>")}
    data = ask(gap, "advice", "--month", "2026-05")
    assert data["meta"]["no_register"] == ["Minister of Health"] and not data["meta"]["full_list"]
    assert "NO REGISTER for 2026-05" in data["meta"]["note"]
    data = ask(gap, "advice", "--month", "2026-05", "--minister", "mental-health")
    assert data["meta"]["no_register"] == [] and data["meta"]["full_list"]
    assert ask(SITE, "advice", "--month", "2026-04")["meta"]["no_register"] == []
    for words in (("--month", "April"), ("--month", "2026-13"), ("--month", "2026-05"), ("--month", "2026-04", "--minister", "Smith"), ()):
        ask(SITE, "advice", *words, code=2)
    check_failures(SITE, TABLE, "advice", "--month", "2026-04", "--minister", "health")
    data = ask(SITE, "registers", "--year", "2026")
    assert [x["month"] for x in data["results"]] == ["2026-04", "2026-04"] and data["meta"]["latest_data"] == "2026-04"
    ask(SITE, "registers", "--year", "2019", code=2)


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_fixtures()
        report["checks"].append("feeds, search, pages, registers, partial answers and failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
