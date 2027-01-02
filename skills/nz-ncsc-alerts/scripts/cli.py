#!/usr/bin/env python3
"""Alerts published by New Zealand's National Cyber Security Centre (NCSC)."""
from __future__ import annotations

import re
import time
from datetime import date, datetime
from typing import Any

import skill_base as base
from skill_base import Answer, ArgumentParser, SkillError

SKILL = "nz-ncsc-alerts"
HOSTS = ("www.ncsc.govt.nz",)
LIST = "https://www.ncsc.govt.nz/alerts/"
PUBLISHER = "National Cyber Security Centre (NCSC), New Zealand"
LICENCE = "CC BY 4.0 (https://www.ncsc.govt.nz/legal-privacy-and-copyright/)"
MOST_PAGES = 40
PAUSE = 0.5  # seconds between pages. The site answers 403 for a while after many quick requests
QUIET_DAYS = 120  # the longest gap between alerts so far is far shorter


def first(node: Any, selector: str) -> str:
    """The text of the first match under *node*."""
    kind, name = selector.split(".")
    return next((base.words(n) for n in node.walk() if (not kind or n.tag == kind) and name in n.get("class").split()), "")


class Alerts:
    """The alert list, newest first, read one page at a time only as far as needed."""

    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []
        self.warnings: list[str] = []
        self.skipped = 0
        self.next: str | None = LIST
        self.read = 0
        self.failure: SkillError | None = None

    def more(self) -> bool:
        """Read one more page. False when there is none, or when a later page could not be read."""
        if self.next is None:
            return False
        url = self.next
        self.next = None
        here = int(m[1]) if (m := re.search(r"start=(\d+)", url)) else 0
        try:
            if self.read:
                time.sleep(PAUSE)
            page = base.fetch_page(url, HOSTS)
            links = [a for a in page.find("a") if a.get("class")]
            cards = [a for a in links if "card__link" in a.get("class").split()]
            pages = {int(m[1]): a.get("href") for a in links
                     if "explore-pagination__link" in a.get("class").split() and (m := re.search(r"[?&]start=(\d+)", a.get("href")))}
            later = sorted(n for n in pages if n > here)
            if not cards and self.read and pages and not later:
                return False  # the site links one empty page after the last alert
            if not cards:
                raise SkillError(6, f"No alerts could be found on {url}")
        except SkillError as exc:
            if not self.read:
                raise
            self.failure = exc
            self.warnings.append(f"Older alerts were not read: {exc}")
            self.skipped += 1
            return False
        self.read += 1
        seen = {r["url"] for r in self.rows}
        if all(base.absolute(LIST, card.get("href")) in seen for card in cards):
            self.skipped += 1
            self.warnings.append(f"The alert page at {url} repeats earlier entries")
            return False
        for card in cards:
            title, when = first(card, "h3.card__title"), base.long_date(first(card, "p.card__date"))
            target = base.absolute(LIST, card.get("href"))
            if not target.startswith(LIST) or target == LIST:
                self.skipped += 1
                self.warnings.append(f"Skipped an alert without an NCSC alert link: {title}")
                continue
            if target in seen:
                continue
            if not title or when is None:
                self.skipped += 1
                self.warnings.append(f"Skipped an alert without a readable {'date' if title else 'title'}: {title or target}")
                continue
            seen.add(target)
            self.rows.append({"title": title, "published": when.isoformat(), "category": first(card, "h4.card__category") or None, "url": target})
        if later and self.read < MOST_PAGES:
            self.next = base.absolute(LIST, pages[later[0]])
        elif later:
            self.skipped += 1
            self.warnings.append(f"Stopped after {MOST_PAGES} pages")
        elif not pages:
            self.skipped += 1
            self.warnings.append("The links to older alerts are missing from the page, so the search may be incomplete")
        return True


def day(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise SkillError(2, f"{text!r} is not a date. Use YYYY-MM-DD") from exc


def alerts(args: Any) -> Answer:
    if not 1 <= args.limit <= 200:
        raise SkillError(2, "--limit must be from 1 to 200")
    since = day(args.since) if args.since else None
    if since and since > base.today():
        raise SkillError(2, f"--since {since} is in the future")
    wanted = base.plain(args.query or "").split()
    if args.query is not None and not wanted:
        raise SkillError(2, "--query needs a word to look for")
    found = Alerts()
    found.more()
    if args.category:
        while found.more():
            pass
        try:
            category = base.pick(args.category, sorted({r["category"] for r in found.rows if r["category"]}), "category")
        except SkillError:
            if found.failure:
                raise found.failure
            if found.skipped or any(not r["category"] for r in found.rows):
                raise SkillError(6, "Could not verify the category against the incomplete alert list")
            raise
        missing = sum(not r["category"] for r in found.rows)
        if missing:
            found.skipped += missing
            found.warnings.append(f"{missing} alerts had no readable category")

    def chosen() -> list[dict[str, Any]]:
        return [r for r in found.rows if (since is None or r["published"] >= since.isoformat())
                and (not args.category or r["category"] == category)
                and all(any(word.startswith(w) for word in base.plain(r["title"]).split()) for w in wanted)]
    while len(chosen()) <= args.limit and not (since and found.rows and found.rows[-1]["published"] < since.isoformat()) and found.more():
        pass
    rows = chosen()
    if not found.rows:
        raise SkillError(6, f"No alert on {LIST} could be read")
    newest = found.rows[0]["published"]
    age = (base.today() - date.fromisoformat(newest)).days
    old = [f"The newest alert listed is {age} days old. Check {LIST} in case the list has stopped updating"] if age > QUIET_DAYS else []
    span = f"{len(found.rows)} alerts published from {found.rows[-1]['published']} to {found.rows[0]['published']}"
    empty = f"No match in {span}." + (" Only titles are searched, so an alert may mention this in its text or use another name" if wanted else "")
    return Answer(rows[:args.limit], source_url=LIST, latest_data=newest, warnings=old + found.warnings, skipped=found.skipped, empty=empty,
                  searched=span, more_available=len(rows) > args.limit)


def alert(args: Any) -> Answer:
    match = re.fullmatch(r"(?:https?://(?:www\.)?ncsc\.govt\.nz)?/?(?:alerts/)?([a-z0-9][a-z0-9-]*)/?(?:[?#].*)?", args.alert.strip())
    if not match or match[1] == "alerts":
        raise SkillError(2, f"{args.alert!r} is not an NCSC alert link. Use the url from the alerts command")
    url = f"{LIST}{match[1]}/"
    page = base.fetch_page(url, HOSTS, missing=f"NCSC has no alert at {url}")
    title, printed, tlp = (first(page.root, s) for s in ("h2.advisory-page-title", "p.content__detail--date", "span.content__detail--tlp-rating"))
    when = base.long_date(printed)
    if not title or when is None:
        raise SkillError(6, f"The alert page no longer has a title and date where expected: {url}")
    clock = re.match(r"(\d{1,2}):(\d\d)\s*([AP]M)", printed, re.I)
    published = when.isoformat()
    warnings = [] if tlp else ["The page shows no TLP marking"]
    if clock and not (1 <= int(clock[1]) <= 12 and int(clock[2]) < 60):
        warnings.append("The publication time was unreadable. Only the date is shown")
    elif clock and (int(clock[1]), clock[2], clock[3].upper()) != (12, "00", "AM"):  # midnight is what the site shows when no time was set
        moment = datetime.strptime(f"{when.isoformat()} {clock[1]}:{clock[2]} {clock[3].upper()}", "%Y-%m-%d %I:%M %p")
        published = moment.replace(tzinfo=base.nztime.new_zealand()).isoformat(timespec="minutes")
    article = next((n for n in page.root.walk() if n.tag == "article" and "content-wrap" in n.get("class").split()), None)
    summary = first(page.root, "div.advisory-page-intro")
    text = base.words(article) if article else summary
    if not summary:
        warnings.append("The page has no introduction where expected. Open the link to read the alert")
    row = {"title": title, "published": published, "published_as_shown": printed, "tlp": tlp or None, "summary": summary or None,
           "cves_mentioned": sorted(set(re.findall(r"CVE-\d{4}-\d{4,7}", text))), "url": url}
    return Answer([row], source_url=url, latest_data=when.isoformat(), warnings=warnings)


def build() -> ArgumentParser:
    parser = ArgumentParser(prog="cli.py", description="New Zealand NCSC cyber security alerts")
    commands = parser.add_subparsers(dest="command", required=True)
    many = commands.add_parser("alerts", help="newest alerts, or those that match")
    many.add_argument("--query", help="words that must all be in the title, such as 'cisco' or a CVE number")
    many.add_argument("--category", help="such as 'scam alerts'")
    many.add_argument("--since", help="published on or after YYYY-MM-DD")
    many.add_argument("--limit", type=int, default=12, help="most alerts to return (default 12)")
    many.set_defaults(run=alerts)
    one = commands.add_parser("alert", help="one alert's summary, time and TLP marking")
    one.add_argument("alert", help="the url from the alerts command")
    one.set_defaults(run=alert)
    for command in (many, one):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build, skill=SKILL, source_url=LIST, publisher=PUBLISHER, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
