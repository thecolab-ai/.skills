#!/usr/bin/env python3
"""Offline checks of the days, the printed totals, gaps, unpublished dates and errors."""
import json
from pathlib import Path

import cli
import customs
from contract_test import audit_skill
from fake_pdf import pdf
from fake_site import ask, check_failures, read

REPORTS = json.loads(read("reports.json"))  # rows of the real reports, December 2022 and 2025, January and November 2026
URL: dict[str, str] = {}


def table(pages: list, **changes: str | None) -> bytes:
    """A report as a PDF, with some rows changed or, for None, dropped. Keys are dates as d11_11_2026."""
    changes = {key[1:].replace("_", "/"): row for key, row in changes.items()}
    out = []
    for page in pages:
        rows = [changes.get(row.split(" | ")[0], row) for row in page]
        out.append([row if " | " not in row else list(zip((60, 200, 340, 480), row.split(" | "))) for row in rows if row])
    return pdf(out)


SITE = {cli.PAGE: read("page.html")}
for node in customs.Page(SITE[cli.PAGE].decode(), cli.PAGE).find("a"):
    match = cli.SPAN.fullmatch(customs.text_of(node))
    if match:
        URL[match[2][-4:]] = customs.urljoin(cli.PAGE, node.get("href"))
SITE.update({URL[year]: table(pages) for year, pages in REPORTS.items()})


def check_fixtures() -> int:
    assert sorted(URL) == [str(year) for year in range(2020, 2027)]
    data = ask("days", "2026-11-30", site=SITE)
    row, = data["results"]
    assert (row["arrivals"], row["departures"], row["unit"]) == (21268, 20804, "passengers") and row["report_url"] == URL["2026"]
    assert data["meta"]["latest_data"] == "2026-11-30" and data["meta"]["reports"][0]["released_printed"] == "2 DECEMBER 2026"
    assert not data["meta"]["partial"]
    # Two reports, over the new year.
    rows = ask("days", "2025-12-30", "2026-01-02", site=SITE)["results"]
    assert [(r["date"], r["arrivals"], r["departures"]) for r in rows] == [
        ("2025-12-30", 24644, 24663), ("2025-12-31", 22075, 23312), ("2026-01-01", 24494, 25906), ("2026-01-02", 24299, 25719)]
    # Older reports print numbers without commas, and one has a release date that cannot be right.
    data = ask("days", "2022-12-31", site=SITE)
    assert data["results"][0]["departures"] == 17503 and "looks like a misprint" in data["meta"]["notes"][0]
    assert ask("days", "2026-11-01", "2026-11-30", "--limit", "3", site=SITE)["meta"]["truncated"]

    # Days not out yet are said, and a question only about them is an error rather than a zero.
    late = ask("days", "2026-11-29", "2026-12-05", site=SITE)
    assert late["meta"]["returned"] == 2 and late["meta"]["partial"] and "5 day(s) asked for are not published" in late["meta"]["notes"][0]
    assert "2020-01-01 to 2026-11-30" in ask("days", "2026-12-25", site=SITE, code=2)["error"]["message"]
    ask("days", "2019-12-31", site=SITE, code=2)
    # A day the report skips, prints twice or garbles is named and the others come back.
    gap = ask("days", "2026-01-30", "2026-11-02", site=SITE)
    assert gap["meta"]["returned"] == 4 and gap["meta"]["partial"] and "273 day(s) are missing" in gap["meta"]["notes"][0]
    for change in ("11/11/2026 | 21,x83 | 17,000", "11/11/2026 | 21,083", "10/11/2026 | 1 | 2", "11/13/2026 | 1 | 2", "11/11/2025 | 1 | 2"):
        odd = ask("days", "2026-11-09", "2026-11-12", site={**SITE, URL["2026"]: table(REPORTS["2026"], d11_11_2026=change)})
        assert odd["meta"]["partial"] and odd["meta"]["skipped"] == 1 and "2026-11-11" not in {r["date"] for r in odd["results"]}
        assert "could not be read" in odd["meta"]["notes"][0] and any("printed days add to" in n for n in odd["meta"]["notes"])
    ask("days", "2026-11-11", site={**SITE, URL["2026"]: table(REPORTS["2026"], d11_11_2026=None)}, code=6)
    # A printed zero is a real count.
    zero = ask("days", "2026-11-11", site={**SITE, URL["2026"]: table(REPORTS["2026"], d11_11_2026="11/11/2026 | 0 | 241")})
    assert zero["results"][0]["arrivals"] == 0 and not zero["meta"]["partial"]

    data = ask("months", "2026", site=SITE)
    november = data["results"][-1]
    assert (november["month"], november["arrivals"], november["departures"]) == ("2026-11", 607250, 572451)
    assert november["matches_daily_rows"] and november["days_listed"] == 30 and data["meta"]["partial"] and "2026-02" in data["meta"]["notes"][0]
    ask("months", "2027", site=SITE, code=2)
    for args in (("days", "2026-02-30"), ("days", "2026-11-02", "2026-11-01"), ("days",), ("months", "26"), ()):
        ask(*args, site=SITE, code=2)
    # One link with odd dates does not lose the other years, and its own year is not called unpublished.
    for wrong in (b"to 30 November", b"to 30 November 2025", b"to 31 November 2026"):
        odd = {**SITE, cli.PAGE: SITE[cli.PAGE].replace(b"to 30 November 2026", wrong)}
        assert "cannot be read" in ask("days", "2026-11-30", site=odd, code=6)["error"]["message"]
        ask("months", "2026", site=odd, code=6)
        other = ask("days", "2025-12-31", site=odd)
        assert other["meta"]["returned"] == 1 and "1 linked report(s) cannot be read" in other["meta"]["notes"][0]
    # An interior gap is not evidence that Customs never published the year.
    gap_site = {**SITE, cli.PAGE: SITE[cli.PAGE].replace(
        b"Air passenger arrivals and departures from 1 January 2025", b"Daily passengers 2025")}
    ask("months", "2025", site=gap_site, code=6)
    ask("days", "2025-12-01", site=gap_site, code=6)
    span = ask("days", "2025-12-31", "2026-01-01", site=gap_site)
    assert span["meta"]["partial"] and "not published" not in str(span["meta"]["notes"])
    # The total survives a lost daily row, but the comparison is incomplete.
    short = {**SITE, cli.PAGE: SITE[cli.PAGE].replace(b"1 January 2025", b"1 December 2025"),
             URL["2025"]: table(REPORTS["2025"], d02_12_2025=None)}
    month = ask("months", "2025", site=short)
    assert month["meta"]["partial"] and "2025-12-02" in str(month["meta"]["notes"])
    assert month["results"][0]["days_listed"] == 30
    # Last month's report left on the page: the longer one is used.
    page = SITE[cli.PAGE].decode()
    link = page[page.rindex("<a", 0, page.index("to 30 November 2026")):]
    link = link[:link.index("</a>") + 4]
    older = link.replace("30 November 2026", "31 October 2026").replace(URL["2026"].rsplit("/", 1)[1], "old.pdf")
    twice = ask("days", "2026-11-30", site={**SITE, cli.PAGE: page.replace(link, older + link).encode()})
    assert twice["results"][0]["arrivals"] == 21268 and "links two reports for 2026" in twice["meta"]["notes"][0]
    ask("days", "2026-11-30", site={**SITE, cli.PAGE: SITE[cli.PAGE].replace(b"Air passenger arrivals", b"Travellers")}, code=6)
    ask("days", "2026-11-30", site={**SITE, URL["2026"]: SITE[URL["2026"]].replace(b"(Arrival)", b"(Crew)")}, code=6)
    return sum(check_failures("days", "2026-11-30", site=SITE, url=url) for url in (cli.PAGE, URL["2026"])) + check_failures("months", "2025", site=SITE, url=URL["2025"])


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
