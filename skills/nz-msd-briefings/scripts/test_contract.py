#!/usr/bin/env python3
"""Contract and parser checks without network access, on trimmed copies of real MSD pages."""
import json

import cli
from test_base import ROOT, base, check_failures, fixture, invoke
from contract_test import audit_skill

RELEASES = "https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/information-releases/"
SOCIAL, CHILD = RELEASES + "reports-to-minister/", RELEASES + "reports-to-the-minister-for-child-poverty-reduction/"
DISABILITY, SENIORS = RELEASES + "reports-to-minister-for-disability-issues/", RELEASES + "reports-to-minister-for-seniors/"
LIST = {"social": SOCIAL + "reports-to-the-minister-for-social-development-and-employment-in-october-2026.html",
        "april": SOCIAL + "reports-to-the-minister-for-social-development-and-employment-in-april-2024.html",
        "child": CHILD + "reports-to-the-minister-for-child-poverty-reduction-in-october-2026.html",
        "disability": DISABILITY + "reports-provided-to-the-minister-for-disability-issues-in-november-2025.html"}
NAMES = [("Social Development and Employment", SOCIAL), ("Child Poverty Reduction", CHILD), ("Disability Issues", DISABILITY), ("Seniors", SENIORS)]
FOUR = "".join(f'<a href="{url}index.html">Reports to the Minister for {name}</a>' for name, url in NAMES)


def page(body):
    return f"<!DOCTYPE html><html><head><title>MSD</title></head><body>{body}</body></html>"


def ask(*args, extra=None, **kw):
    replies = {cli.DIRECTORY: FOUR, SOCIAL + "index.html": fixture("index-social.html"), CHILD + "index.html": fixture("index-child.html"),
               DISABILITY + "index.html": fixture("index-disability.html"), SENIORS + "index.html": fixture("index-seniors.html"),
               LIST["social"]: fixture("list-social.html"), LIST["april"]: fixture("list-table.html"), LIST["child"]: fixture("list-child.html"),
               LIST["disability"]: fixture("list-bold-dates.html"), **(extra or {})}
    replies = {url: page(body) if isinstance(body, str) else body for url, body in replies.items()}
    return invoke(*args, replies=replies, **kw)


def check_answers() -> None:
    found = ask("reports", "--month", "Oct-26", "--query", "jobseeker target")
    assert found["results"] == [{"title": "Quarterly Reporting on the Jobseeker Support Target", "report_number": "REP/26/10/764", "provided": "2026-10-13",
                                 "portfolios": ["Social Development and Employment"], "url": LIST["social"]}]
    assert any("withheld title" in w for w in found["meta"]["warnings"]) and any("officeforseniors.govt.nz" in w for w in found["meta"]["warnings"])
    assert any("Disability Issues: no list for October 2026" in w for w in found["meta"]["warnings"]) and "partial" not in found["meta"]
    every = ask("reports", "--month", "2026-10")
    shared = [r for r in every["results"] if r["report_number"] == "REP/26/10/782"]
    assert len(shared) == 1 and shared[0]["portfolios"] == ["Social Development and Employment", "Child Poverty Reduction"]
    assert [p["reports"] for p in every["meta"]["lists_read"]] == [21, 4] and every["meta"]["returned"] == 21
    hidden = next(r for r in every["results"] if r["report_number"] == "REP/26/10/767")
    assert hidden["title"] == "S9(2)(f)(iv)" and hidden["title_withheld"] is True
    assert ask("reports", "--portfolio", "child")["meta"]["latest_data"] == "October 2026"
    assert ask("reports", "--portfolio", "child", "--query", "10/795")["results"][0]["title"].startswith("Final Information Sharing")
    none = ask("reports", "--portfolio", "child", "--query", "zebra")
    assert none["results"] == [] and "No listed title" in none["meta"]["note"] and "partial" not in none["meta"]


def check_layouts() -> None:
    table = ask("reports", "--portfolio", "msd", "--month", "2024-04")
    assert table["meta"]["returned"] == 46 and table["meta"]["lists_read"][0]["as_at"] == "2024-05-10"
    assert table["meta"]["skipped"] == 1 and table["meta"]["partial"] and any("10/04/2242" in w for w in table["meta"]["warnings"])  # a misprinted year
    assert any("30/04/2025" in w and "typing error" in w for w in table["meta"]["warnings"])
    bold = ask("reports", "--portfolio", "disability", "--month", "2025-11")["results"]
    assert len(bold) == 6 and bold[-1] == {"title": "Early intervention initiatives paper", "report_number": None, "provided": "2025-11-03",
                                           "portfolios": ["Disability Issues"], "url": LIST["disability"]}
    heads = ask("reports", "--portfolio", "disability", "--month", "2025-11", extra={LIST["disability"]: fixture("list-heading-titles.html")})["results"]
    assert [(r["title"], r["report_number"]) for r in heads] == [("S9(2)(f)(iv)", "REP/25/8/636"), ("MSD Monthly Housing Update", None)]
    rows = "".join(f"<tr><td>{c}</td></tr>".replace("|", "</td><td>") for c in
                   ("Title|Date Received|Report Number", "One|REP/21/7/769|2/08/2021", "Two|3/08/2021|REP/18/12/1682 1683", "[9(2)(f)(iv)]|4/08/2021|N/A"))
    odd = cli.from_table(cli.base.empty_page.read(f"<table>{rows}</table>").find("table")[0])
    assert [(r["number"], r["day"].isoformat()) for r in odd] == [("REP/21/7/769", "2021-08-02"), ("REP/18/12/1682 1683", "2021-08-03"), ("N/A", "2021-08-04")]
    block = page("<h3>4 August 2026</h3><p>Launch event Report number: REP/26/8/628</p><h3>5 August 2026</h3><p>Performance</p><p>Report Report number: REP/25/10/859</p>")
    assert [(r["title"], r["number"], r["day"].day) for r in cli.from_headings([cli.base.empty_page.read(block).root])] == [
        ("Launch event", "REP/26/8/628", 4), ("Performance", "REP/25/10/859", 5)]
    assert cli.WITHHELD.match("[9(2)(f)(iv)]") and cli.WITHHELD.match("S9(2)(f)(iv) and S9(2)(g)(i)") and not cli.WITHHELD.match("S9(2)(f)(iv) Housing advice")


def check_weeks() -> None:
    """Weekly lists cross months. 27 February 2023 is in both February and March, by the date of each report."""
    def week(*rows):
        cells = "".join(f"<tr><td>{t}</td><td>{n}</td><td>{d}</td></tr>" for t, n, d in (("Title", "Report Number", "Date Received"), *rows))
        return f'<div class="block"><p>Reports as at 1 April 2023</p><table>{cells}</table></div>'
    link = SOCIAL + "reports-to-the-minister-for-social-development-and-employment-{}-2023.html"
    lists = {link.format("20-february"): week(("A", "REP/23/2/1", "21/02/2023")), link.format("6-march"): week(("D", "REP/23/3/4", "7/03/2023")),
             link.format("27-february"): week(("B", "REP/23/2/2", "28/02/2023"), ("C", "REP/23/3/3", "2/03/2023"))}
    for name, titles in (("2023-02", "BA"), ("2023-03", "DC")):
        rows = ask("reports", "--portfolio", "msd", "--month", name, extra=lists)["results"]
        assert "".join(r["title"] for r in rows) == titles, rows


def check_faults() -> None:
    gone = fixture("list-child.html").replace(b"Report number: REP/26/10/789", b"Number REP/26/10/789")
    lost = ask("reports", "--portfolio", "child", extra={LIST["child"]: gone})
    assert lost["meta"]["partial"] and any("Listed but not read" in w and "REP/26/10/789" in w for w in lost["meta"]["warnings"])
    empty = '<div class="block"><p>Below is a list of reports.</p></div>'
    ask("reports", "--portfolio", "child", extra={LIST["child"]: empty}, expected=6)
    some = ask("reports", "--month", "2026-10", extra={LIST["child"]: empty})
    assert some["meta"]["partial"] and some["meta"]["returned"] == 21 and any("left out" in w for w in some["meta"]["warnings"])
    for text in ("<p>No reports were provided in October 2026.</p>", "<table><tr><td>Title</td><td>Report Number</td><td>Date Received</td></tr>"
                 "<tr><td>No reports were provided from MSD to the Minister</td><td></td><td></td></tr></table>"):
        nil = ask("reports", "--portfolio", "child", extra={LIST["child"]: f'<div class="block">{text}</div>'})
        assert nil["results"] == [] and "partial" not in nil["meta"]
    ask("reports", "--month", "2026-10", extra={LIST["child"]: base.nzfetch.Blocked("HTTP 403")}, expected=4)


def check_none_given() -> None:
    """MSD's index names the months it gave no reports. That is an empty answer, not a month it has not published."""
    index = fixture("index-child.html").decode()
    said = index.replace('<a ', '<a href="' + CHILD + 'index.html">November 2026 \u2013 No reports</a> September 2026 - No reports <a ', 1)
    assert said != index
    replies = {CHILD + "index.html": said}
    nil = ask("reports", "--portfolio", "child", "--month", "2026-11", extra=replies)
    assert nil["results"] == [] and "gave no reports: Child Poverty Reduction, November 2026" in nil["meta"]["note"] and "partial" not in nil["meta"]
    newest = ask("reports", "--portfolio", "child", extra=replies)  # October is the newest list, and November had none
    assert newest["results"] and any("no reports" in w and "November 2026" in w and "September" not in w for w in newest["meta"]["warnings"])
    listed = ask("lists", "--portfolio", "child", extra=replies)["results"]
    assert listed[0]["list"] == "November 2026" and listed[0]["no_reports"] is True and len(listed) == 4
    ask("reports", "--portfolio", "child", "--month", "2026-12", extra=replies, expected=2)  # not published yet is still an error
    weeks = cli.nil_periods("8 January 2024 Nil reports received week commencing 25 December 20 November 2023 Nil reports received week commencing 13 November")
    assert [(d.isoformat(), w) for d, w in weeks] == [("2023-12-25", True), ("2023-11-13", True)]
    down = ask("reports", "--month", "2026-10", extra={DISABILITY + "index.html": base.nzfetch.FetchError("timed out")})
    assert down["meta"]["returned"] == 21 and down["meta"]["partial"] and any("Disability Issues left out" in w for w in down["meta"]["warnings"])


def check_input() -> None:
    for args in (("--portfolio", "health"), ("--month", "2026-13"), ("--month", "soon"), ("--month", "2027-01"), ("--query", " "), ("--portfolio", ""),
                 ("--month", "2026-10", "--since", "2026-09")):
        ask("reports", *args, expected=2)
    ask("reports", "--portfolio", "seniors", expected=7)
    assert len(ask("lists")["results"]) == 4 and len(ask("lists", "--portfolio", "child")["results"]) == 2
    many = "".join(f'<a href="{SOCIAL}{y}-{m}.html">{m} {y}</a>' for y in (2024, 2025) for m in ("January", "March", "April", "May", "June", "July", "August", "October", "November", "December"))
    ask("reports", "--portfolio", "msd", "--since", "2024-01", extra={SOCIAL + "index.html": many}, expected=2)
    real = invoke("lists", replies={cli.DIRECTORY: fixture("directory.html")})["results"]
    assert [r["portfolio"] for r in real] == ["Social Development and Employment", "Associate Minister for Social Development and Employment",
                                              "Disability Issues", "Seniors", "Youth", "Associate Minister of Housing", "Child Poverty Reduction"]
    check_failures(cli.DIRECTORY, "lists")


def check_regression() -> None:
    def child(html, expected=0):
        return ask("reports", "--portfolio", "child", extra={LIST["child"]: f'<div class="block">{html}</div>'}, expected=expected)

    child("<p>No reports could be loaded.</p>", expected=6)
    child("<p>3 October 2026</p><p>Report number: REP/26/10/795</p>", expected=6)
    assert child("<p>No reports were provided in October 2026.</p>")["meta"]["no_reports"][0]["list"] == "October 2026"
    assert cli.from_table(base.empty_page.read("<table><tr></tr></table>").find("table")[0]) == []
    earlier = LIST["child"].replace("october", "september")
    result = ask("reports", "--portfolio", "child", "--since", "2026-09",
                 extra={LIST["child"]: base.nzfetch.FetchError("down"), earlier: '<div class="block"><p>2 September 2026</p><p>Example</p><p>Report number: REP/26/9/1</p></div>'})
    assert result["meta"]["partial"] and result["meta"]["latest_data"] == "September 2026"


def check_all() -> None:
    check_regression()
    for check in (check_answers, check_layouts, check_weeks, check_none_given, check_faults, check_input):
        check()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_all()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
