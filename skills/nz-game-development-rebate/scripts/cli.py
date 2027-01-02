#!/usr/bin/env python3
"""List recipients, totals, rules and dates of New Zealand's Game Development Sector Rebate."""
from __future__ import annotations

import re
import sys
from datetime import datetime, time
from urllib.parse import urljoin

import webpage
from webpage import InputError, Node, Parser, get_tree, matches, query_text, skips, visible_date

from nztime import NZ  # noqa: E402

SITE = "https://www.nzonair.govt.nz"
SCHEME = f"{SITE}/funding/game-development-sector-rebate-scheme-gdsr/"
RECIPIENTS = f"{SCHEME}gdsr-recipients/"
RELEASES = f"{SITE}/news/?type=media-releases"
HOSTS = {"www.nzonair.govt.nz"}
PUBLISHER = "NZ On Air"
LICENCE = ("© NZ On Air. Free accurate reproduction with source and copyright acknowledgement: "
           "https://www.nzonair.govt.nz/copyright-and-terms-use/")
FIRST_ROUND = "2024-06-01"  # the first recipients were announced on 14 June 2024
MAX_PAGES = 15
AMOUNT = re.compile(r"\$[\d.,]+ ?(?:m\b|million|billion)", re.I)
PAID_OUT = re.compile(r"\bdistributed\b|\bwill receive\b|\bin total rebates\b", re.I)
UNDATED = "The page does not say when it was last updated."


def year_list(section: Node) -> tuple[int, list[dict], list[str], list[str]]:
    """One year's list. Studios are bullets or paragraphs, under dollar bands where those are published."""
    heading = section.one("summary").text()
    year = re.search(r"\b(20\d\d)\b", heading)
    if not year:
        raise ValueError(f"no year in {heading!r}")
    rows, skipped, empty, band = [], [], [], None
    for node in section.one("div", "rich-text").all("p li h3 h4"):
        text = node.text()
        if not text or text.startswith("*") or (node.tag == "p" and node.parent.tag == "li"):
            continue
        if node.tag != "li" and text.startswith("$"):
            band = text
            empty.append(band)
        elif re.fullmatch(r"\W*N/?A\W*", text, re.I):
            continue  # the source's mark for a band nobody was in
        elif text.startswith("$") or len(text) > 80:
            skipped.append(f"{year[1]}: {text[:80]!r} is not a studio name")
        else:
            rows.append({"year": int(year[1]), "studio": text, "band_nzd": band})
            if band in empty:
                empty.remove(band)
    return int(year[1]), rows, skipped, empty


def recipients(args):
    args.asked["url"] = RECIPIENTS
    page, when = get_tree(RECIPIENTS, HOSTS)
    main = page.one("main")
    sections = main.all("details")
    if not sections:
        raise ValueError("no yearly lists")
    rows, skipped, years = [], [], {}
    for section in sections:
        try:
            year, found, bad, empty = year_list(section)
        except ValueError as exc:
            skipped.append(f"a yearly list ({exc})")
            continue
        if year in years:
            raise ValueError(f"{year} is listed twice")
        years[year] = {"recipients": len(found), "bands_published": any(r["band_nzd"] for r in found),
                       "bands_with_nobody": empty}
        rows += found
        skipped += bad or ([] if found else [f"{year}: the list is empty"])
    if not rows:
        raise ValueError("no studios listed")
    if args.year is not None and args.year not in years:
        raise InputError(f"no list for {args.year}. Years published: {', '.join(str(y) for y in years)}")
    chosen = [r for r in rows if (not args.year or r["year"] == args.year)
              and (not args.studio or matches(args.studio, r["studio"]))]
    policy = [p.text() for p in main.all("p") if "two years after" in p.text()]
    facts = {"source_url": RECIPIENTS, "retrieved_at": when, "latest_data": str(max(years)), "returned": len(chosen),
             "years": years, "disclosure": policy[0] if policy else None, **skips(skipped),
             "warnings": [UNDATED + " Its newest list is for " + f"{max(years)}."]}
    if not chosen:
        facts["note"] = "No listed studio matches. Names change between years, so try one word of the name."
    return chosen, facts


def moment(text: str) -> dict:
    """The displayed date and time. The datetime attribute is malformed on this page."""
    found = re.fullmatch(r"(\w{3} \d{1,2} \w+,? \d{4})(?: (\d{1,2})(?::(\d\d))? ([ap])\.?m\.?)?", text)
    if not found:
        raise ValueError(f"unreadable date {text!r}")
    day = visible_date(found[1], "%a %d %B %Y", "%a %d %b %Y")
    if not found[2]:
        return {"date": day, "time": None, "at": None}
    hour, minute = int(found[2]), int(found[3] or 0)
    if not 1 <= hour <= 12:
        raise ValueError(f"unreadable time {text!r}")
    clock = time(hour % 12 + 12 * (found[4] == "p"), minute)
    return {"date": day, "time": clock.isoformat("minutes"),
            "at": datetime.combine(datetime.fromisoformat(day), clock, NZ).isoformat()}


def scheme(args):
    args.asked["url"] = SCHEME
    page, when = get_tree(SCHEME, HOSTS)
    main = page.one("main")
    rows, skipped, section = [], [], None
    bodies = {id(n) for body in main.all("div", "rich-text") for n in body.walk()}
    for node in main.walk():
        if node.tag in ("h2", "h3", "h4", "summary"):
            section = node.text() or section
        elif id(node) in bodies and node.tag in ("p", "li") and node.parent.tag != "li" and node.text():
            rows.append({"kind": "rule", "section": section, "text": node.text()})
    if not any("%" in r["text"] and "rebate" in r["text"].lower() for r in rows):
        raise ValueError("no rebate rules")
    for card in main.all("div", "deadline"):
        name = " ".join(h.text() for h in card.all("h3"))
        labels, values = card.all("dt"), card.all("dd")
        if not labels or len(labels) != len(values):
            skipped.append(f"{name}: missing date or label, so dates cannot be paired")
            continue
        for label, value in zip(labels, values):
            try:
                rows.append({"kind": "date", "round": name, "label": label.text().rstrip(": "), **moment(value.text())})
            except ValueError as exc:
                skipped.append(f"{name}, {label.text()} ({exc})")
    files = [{"title": a.text().removeprefix("Download: "), "url": urljoin(SCHEME, a["href"])}
             for a in main.all("a", "document__link")]
    facts = {"source_url": SCHEME, "retrieved_at": when, "returned": len(rows), "documents": files,
             **skips(skipped), "warnings": [UNDATED]}
    if not any(r["kind"] == "date" for r in rows):
        facts["warnings"].append("The page shows no readable registration or application dates at present.")
    return rows, facts


def announcements(args) -> tuple[list[dict], list[str]]:
    """Media releases that name a year's recipients, newest first."""
    found, skipped, number, pages, oldest = [], [], 1, 1, "9999"
    while number <= pages and oldest > FIRST_ROUND:
        if number > MAX_PAGES:
            raise ValueError("the list of media releases is longer than expected")
        url = f"{RELEASES}&p={number}"
        args.asked["url"] = url
        main = get_tree(url, HOSTS)[0].one("main")
        shown = re.fullmatch(r"Page (\d+) of (\d+)", main.one("p", "pagination__info").text())
        tiles = main.all("div", "tile")
        if not shown or int(shown[1]) != number or not tiles:
            raise ValueError(f"no page {number} of media releases")
        pages = int(shown[2])
        for tile in tiles:
            anchor = tile.one("a", "tile__link")
            wanted = "GDSR" in anchor.text() and re.search(r"recipients|data released", anchor.text(), re.I)
            try:
                published = visible_date(tile.one("time", "tile__date").text())
            except ValueError as exc:
                skipped += [f"{anchor.text()} ({exc})"] if wanted else []
                continue
            oldest = min(oldest, published)
            if wanted:
                found.append({"title": anchor.text(), "published": published, "url": urljoin(SITE, anchor["href"])})
        number += 1
    if not found:
        raise ValueError("no recipient announcements among the media releases")
    return found, skipped


def totals(args):
    releases, skipped = announcements(args)
    rows = []
    for release in releases:
        args.asked["url"] = release["url"]
        page, when = get_tree(release["url"], HOSTS)
        texts = [n.text() for body in page.one("main").all("div", "rich-text") for n in body.all("p li")]
        said = [t for t in texts if AMOUNT.search(t) and PAID_OUT.search(t)]
        if said:
            rows.append({**release, "statements": said})
        else:
            skipped.append(f"{release['title']} (no total found, see {release['url']})")
    if not rows:
        raise ValueError("no totals in the announcements")
    return rows, {"source_url": RELEASES, "retrieved_at": when, "returned": len(rows),
                  "latest_data": max(r["published"] for r in rows), **skips(skipped),
                  "warnings": ["Totals are quoted as announced. A later release can restate an earlier year's figure or count."]}


def build() -> Parser:
    parser = Parser(prog="cli.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    commands = {
        "recipients": (recipients, "studios that received the rebate, by year"),
        "totals": (totals, "what NZ On Air announced was paid out each year"),
        "scheme": (scheme, "the published rules, guidelines links and coming dates"),
    }
    for name, (lookup, text) in commands.items():
        command = sub.add_parser(name, help=text, description=text)
        command.set_defaults(lookup=lookup)
        command.add_argument("--json", action="store_true", help="machine-readable output")
        if name == "recipients":
            command.add_argument("--year", type=int, help="rebate year, from 2024")
            command.add_argument("--studio", type=query_text, help="words from the studio's name")
    return parser


def show(rows: list[dict], meta: dict):
    if "note" in meta:
        yield meta["note"]
    heading = None
    for row in rows:
        if "studio" in row:
            if (row["year"], row["band_nzd"]) != heading:
                heading = (row["year"], row["band_nzd"])
                yield f"\n{row['year']}, {'NZ' + row['band_nzd'] if row['band_nzd'] else 'amounts not published'}"
            yield f"  {row['studio']}"
        elif "statements" in row:
            yield f"\n{row['published']}  {row['title']}\n    {row['url']}"
            yield from (f"  - {text}" for text in row["statements"])
        elif row["kind"] == "date":
            yield f"{row['round']}: {row['label']} {row['date']}{' ' + row['time'] + ' New Zealand time' if row['time'] else ''}"
        else:
            if row["section"] != heading:
                heading = row["section"]
                yield f"\n{heading or ''}"
            yield f"- {row['text']}"
    for year, facts in meta.get("years", {}).items():
        if any(r["year"] == year for r in rows):
            yield f"\n{year}: {facts['recipients']} studios on the full list"
            if facts["bands_with_nobody"]:
                yield f"    nobody in: {'; '.join(facts['bands_with_nobody'])}"
    if meta.get("disclosure"):
        yield f"\n{meta['disclosure']}"
    for file in meta.get("documents", []):
        yield f"{file['title']}: {file['url']}"


def main(argv: list[str] | None = None) -> int:
    return webpage.run(sys.argv[1:] if argv is None else argv, build, show,
                       source=RECIPIENTS, publisher=PUBLISHER, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
