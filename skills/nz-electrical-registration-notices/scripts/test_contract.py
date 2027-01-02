#!/usr/bin/env python3
"""Exercise the notice, class changes and news parsers offline."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOTICE, PAGES, SITE, ask, fixture

nzfetch = cli.ewrb.nzfetch
PAGE = {name: PAGES[url] for url, name in SITE.items()}


def good(*argv, **changed):
    data = ask(*argv, **changed)
    assert "error" not in data, data["error"]
    meta = data["meta"]
    assert meta["source_url"].startswith(cli.ewrb.ROOT) and meta["retrieved_at"].endswith("Z") and "status" not in data
    text = io.StringIO()
    with redirect_stdout(text):
        assert cli.ewrb.emit(data, [], cli.show) == 0
    assert meta["source_url"] in text.getvalue() and ("PARTIAL" in text.getvalue()) == meta["partial"]
    return data


def bad(code, *argv, **changed):
    data = ask(*argv, **changed)
    assert data.get("error", {}).get("code") == code and data["results"] == [], data
    return data["error"]


def change(name, old, new, count=1):
    assert old in PAGE[name], old
    return PAGE[name].replace(old, new, count)


def check_classes():
    listed = good("classes")
    assert listed["meta"]["source_url"] == NOTICE and listed["meta"]["issued"] == "2025-08-01" and not listed["meta"]["partial"]
    assert {r["item"]: r["commences"] for r in listed["results"]} == {
        1: "2025-08-04", 6: "2026-09-01", 10: "2025-08-04", 18: "2026-09-01", 22: "2026-09-01", 27: "2026-09-01",
        36: "2025-08-04", 37: "2025-08-04"}
    assert good("classes", "--search", "zzz")["results"] == []
    # An exact name is that class alone. Words can match several, and an item number works too.
    assert [r["item"] for r in good("class", "ELECTRICIAN")["results"]] == [6]
    assert [r["item"] for r in good("class", "electrician parallel")["results"]] == [10]
    assert [r["item"] for r in good("class", "10")["results"]] == [10]
    endorsed = good("class", "10")["results"][0]
    assert {s["heading"] for s in endorsed["board_summary"]} == {"Electrician", "Endorsed registration classes"}
    assert "    (a) the appropriate design" in endorsed["minimum_standards"]
    assert good("class", "electrician")["meta"]["related_classes"] == ["10 Electrician (Endorsed Mains Parallel Generation Systems)"]
    technician = good("class", "electrical service technician")["results"][0]["prescribed_electrical_work"]
    assert "    (i) replacement of conductors in installations;" in technician

    # A revoked class is reported as revoked, not swapped for one with a similar name.
    for name in ("Distribution Line Mechanic (Endorsed)", "EASQ", "electrical appliance serviceperson (endorsed to disconnect and connect)"):
        row, = good("class", name)["results"]
        assert not row["in_current_notice"] and "has been revoked" in row["board_summary"][0]["text"], name
    assert "6 Electrician" in bad(2, "class", "plumber")["message"]
    bad(2, "class", "99")
    bad(2, "class", " ")
    bad(2, "class")


def regression():
    lost = change("notice-2025.html", "<td>1 September 2026</td>", "")
    bad(6, "classes", notice_2025=lost)
    undated = good("classes", notice_2025=change("notice-2025.html", ">1 September 2026<", ">TBC<"))
    assert undated["meta"]["partial"]
    assert {r["item"] for r in undated["results"] if r["commences"] is None} == {6, 18, 22, 27}
    wrong = good("classes", notice_2025=change("notice-2025.html", "18 (Electrical Installer)", "10 (Electrical Installer)"))
    assert next(r for r in wrong["results"] if r["item"] == 18)["commences"] is None
    bad(6, "classes", notice_2025=change("notice-2025.html", "Notice 2025</h1>", "Notice 2023</h1>"))
    bad(6, "classes", index=change("index.html", "Notice 2025", "Notice TBC"))
    source = PAGE["notice-2025.html"]
    pos = source.rindex("<td>6</td>")
    missing = source[:source.rindex("<tr", 0, pos)] + source[source.index("</tr>", pos) + 5:]
    assert good("class", "electrician", notice_2025=missing)["meta"]["partial"]
    assert good("class", "18")["meta"]["partial"]  # its transition summary is absent in this excerpt
    broken = change("news-legislation.html", 'href="/about-us/news-and-notices/new-warrant-of-electrical-fitness-woef-stickers-now-available/"', "")
    assert good("news", news_legislation=broken)["meta"]["partial"]
    bad(6, "read", "next-phase-of-registration-changes-commences-1-september-2026", announcement=change("announcement.html", "<h1 ", "<h3 "))


def check_notice_damage():
    regression()
    # One row that cannot be read leaves the others standing.
    odd = good("classes", notice_2025=change("notice-2025.html", "<td>37</td>", "<td>?</td>"))
    assert odd["meta"]["partial"] and odd["meta"]["skipped_count"] >= 1
    assert any("Distribution Line Mechanic (Endorsed Supervision)" in s for s in odd["meta"]["skipped"])
    # The 2023 notice named the wrong items in its commencement table: never guess a date from one that disagrees.
    wrong = good("classes", notice_2025=change("notice-2025.html", "18 (Electrical Installer)", "10 (Electrical Installer)"))
    assert next(r for r in wrong["results"] if r["item"] == 10)["commences"] is None and wrong["meta"]["partial"]
    # Without the summary page the notice still answers, and says the transition rules may be missing.
    lost = good("class", "electrician", changes=nzfetch.Blocked("challenge"))
    assert lost["meta"]["partial"] and "transition rules may be missing" in lost["meta"]["skipped"][0]
    bad(4, "class", "EASQ", changes=nzfetch.Blocked("challenge"))
    bad(6, "classes", notice_2025=change("notice-2025.html", "<th>Minimum Standards for Registration</th>", "<th>Other</th>"))
    bad(6, "classes", notice_2025="<html><body>Checking your browser</body></html>")
    bad(6, "classes", index=change("index.html", "Prescribed Classes of Registration", "Something Else", 9))
    bad(6, "classes", index="")
    assert cli.items("Items 2-5, 7 (Electrician) and 10") == [(2, None), (3, None), (4, None), (5, None), (7, "Electrician"), (10, None)]
    # A newer notice in the index is the one that gets read.
    newer = change("index.html", "notice-2023/", "notice-2027/").replace("Electrical Workers) Notice 2023", "Electrical Workers) Notice 2027")
    with patch.object(nzfetch, "fetch_text", side_effect=[newer]):
        assert cli.notices()[1].endswith("notice-2027/")


def check_provisions():
    clauses = good("provisions")
    assert [c["clause"] for c in clauses["results"]] == list(range(1, 11))
    assert "Electrical Installer), 22" in clauses["results"][1]["text"] and "1 September 2026" in clauses["results"][1]["text"]
    revoked = good("provisions", "--search", "revoked")["results"]
    assert {c["clause"] for c in revoked} >= {7, 8} and any("gazette.govt.nz" in link["url"] for link in revoked[0]["links"])
    assert good("provisions", "--search", "zzz")["results"] == []
    current = [n["title"] for n in clauses["meta"]["all_notices"] if n["newest_of_its_title"]]
    assert len(clauses["meta"]["all_notices"]) == 5 and len(current) == 2


def check_news():
    both = good("news")
    assert both["meta"]["total_read"] == 7 and both["results"][0]["published"] == "2026-12-15" == both["meta"]["latest_data"]
    only = good("news", "--category", "registration")
    assert only["meta"]["total_read"] == 4, "the second page repeats the first and must not be counted twice"
    assert good("news", "--limit", "2")["meta"]["truncated"] and len(good("news", "--limit", "2")["results"]) == 2
    assert [r["published"] for r in good("news", "--search", "next phase")["results"]] == ["2026-08-10"]
    assert good("news", "--since", "2030-01-01")["results"] == [] and good("news", "--search", "zzz")["meta"]["total_read"] == 7
    twice = change("news-legislation.html", "/about-us/news-and-notices/could-you-use-your-expertise-to-develop-standards/",
                   "/about-us/news-and-notices/next-phase-of-registration-changes-commences-1-september-2026/")
    shared = [r for r in good("news", news_legislation=twice)["results"] if len(r["categories"]) == 2]
    assert len(shared) == 1

    undated = good("news", news_legislation=change("news-legislation.html", 'datetime="2026-08-10"', 'datetime="soon"'))
    assert undated["meta"]["partial"] and undated["meta"]["skipped"] == ["Updated supervision companion guide and Rules of the Board"]
    page = PAGE["news-legislation.html"]
    empty = page[:page.index('<ul class="c-provider-list">')] + "<p>No news found.</p>" + page[page.index("</ul>", page.index("c-provider-list")) + 5:]
    none = good("news", "--category", "legislation", news_legislation=empty)
    assert none["results"] == [] and none["meta"]["total_read"] == 0 and "latest_data" not in none["meta"]
    bad(6, "news", "--category", "legislation", news_legislation=empty.replace("No news found.", ""))
    bad(6, "news", news_legislation=change("news-legislation.html", 'value="78" selected="selected"', 'value="78"'))
    loading = change("news-registration-1.html", '<ul class="c-provider-list">', '<p>Unable to load results</p><ul class="c-provider-list">')
    bad(6, "news", "--category", "registration", news_registration_1=loading)
    bad(6, "news", news_registration_2=PAGE["news-registration-1.html"])
    bad(5, "news", news_registration_2=nzfetch.FetchError("timed out"))
    for argv in (["--since", "yesterday"], ["--limit", "0"], ["--category", "sport"], ["--search", " "], ["--since", ""]):
        bad(2, "news", *argv)


def check_read():
    slug = "next-phase-of-registration-changes-commences-1-september-2026"
    for name in (slug, f"/about-us/news-and-notices/{slug}/", cli.NEWS + slug):
        row, = good("read", name)["results"]
        assert row["published"] == "2026-08-10" and "\n  - carry out PEW in an endorsed area; and" in row["text"]
    assert any(link["url"].endswith("/registration-new-zealand-experience-pathway/") for link in row["links"])
    for name in ("https://example.org/about-us/news-and-notices/x/", "/complaints/", " ", "../../admin"):
        bad(2, "read", name)
    gone = nzfetch.UnexpectedReply("HTTP 404")
    gone.status = 404
    assert "no announcement" in bad(2, "read", slug, announcement=gone)["message"]
    bad(6, "read", slug, announcement=change("announcement.html", 'class="article-date"', 'class="other"'))
    assert bad(4, "read", slug, announcement=nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"


def check_command_line():
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err), patch.object(nzfetch, "fetch_text", side_effect=nzfetch.Blocked("challenge")):
        assert cli.main(["classes", "--json"]) == 4 and cli.main(["classes"]) == 4
    assert json.loads(out.getvalue())["error"]["type"] == "blocked" and "challenge" in err.getvalue()


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixture()
    check_classes()
    check_notice_damage()
    check_provisions()
    check_news()
    check_read()
    check_command_line()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
