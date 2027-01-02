#!/usr/bin/env python3
"""Titles, dates and numbers of the reports MSD gave its ministers, from MSD's monthly lists."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

import skill_base as base
from skill_base import Answer, ArgumentParser, SkillError

SKILL = "nz-msd-briefings"
HOSTS = ("www.msd.govt.nz",)
DIRECTORY = "https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/information-releases/index.html"
PUBLISHER = "Ministry of Social Development"
LICENCE = "CC BY 4.0 (https://www.msd.govt.nz/about-msd-and-our-work/tools/copyright-statement.html)"
MAX_PAGES = 18
NOTICE = ("Titles only. A listed report has not necessarily been released. MSD publishes each month's list weeks later. "
          "'Provided' is the date MSD lists for the report.")
WITHHELD = re.compile(r"^\[?(?:s(?:ection)?\s*)?\d+\(\d\)\([a-z]+\)(?:\([ivx]+\))?[\s,;and]*(?:(?:s\s*)?\d+\(\d\)\([a-z]+\)(?:\([ivx]+\))?[\s,;and]*)*\]?$", re.I)
Portfolio = tuple[str, str]
Page = tuple[date, bool, str]  # first day, whether it covers one week, link


def portfolios() -> list[Portfolio]:
    """The portfolio lists linked from MSD's information releases page."""
    found: dict[str, str] = {}
    for node in base.fetch_page(DIRECTORY, HOSTS).find("a[href]"):
        target, name = base.absolute(DIRECTORY, node.get("href")), base.words(node)
        if re.search(r"/information-releases/reports-to-[^/]*minister[^/]*/index\.html$", target):
            found.setdefault(target, re.sub(r"^Reports to the (?:Minister (?:for|of) )?", "", name))
    if len(found) < 2:
        raise SkillError(6, f"MSD's information releases page no longer links its lists of reports to ministers: {DIRECTORY}")
    return [(name, target) for target, name in found.items()]


def one(value: str, listed: list[Portfolio]) -> Portfolio:
    wanted = {"msd": "Social Development and Employment", "social development": "Social Development and Employment"}.get(base.plain(value), value)
    name = base.pick(wanted, [n for n, _ in listed], "portfolio")
    return next(p for p in listed if p[0] == name)


def nil_periods(text: str) -> list[tuple[date, bool]]:
    """Months and weeks that MSD's index says had no reports. They have no list to open. The page is newest first."""
    found, last = [], None
    for match in re.finditer(r"\bnil reports received week commencing (\d{1,2} [a-z]+)( 20\d\d)?|((?:\d{1,2} )?[a-z]+ 20\d\d)( ?[-\u2013\u2014:]? ?(?:no|nil) reports\b(?! received))?",
                             text, re.I):
        if match[1]:
            day = base.long_date(match[1] + (match[2] or f" {last.year}")) if match[2] or last else None
            if day and last and day > last and not match[2]:
                day = base.long_date(f"{match[1]} {last.year - 1}")
            if day:
                found.append((day, True))
        else:
            day = base.long_date(match[3]) or base.long_date(f"1 {match[3]}")
            if day and match[4]:
                found.append((day, base.long_date(match[3]) is not None))
        last = day or last
    return found


def pages(portfolio: Portfolio) -> tuple[list[Page], list[tuple[date, bool]]]:
    """Every list of one portfolio, newest first, and the periods with no reports. Older lists cover one week. Links are followed, never built."""
    page = base.fetch_page(portfolio[1], HOSTS)
    folder, found = portfolio[1].rsplit("/", 1)[0] + "/", {}
    elsewhere = None
    for node in page.find("a[href]"):
        target, label = base.absolute(portfolio[1], node.get("href")), base.words(node)
        if target.startswith(folder) and target != portfolio[1]:
            start = base.long_date(label) or base.long_date(f"1 {label}")
            if start:
                found.setdefault(target, (start, base.long_date(label) is not None, target))
        elif re.search(r"\bread the titles on\b", label, re.I):
            elsewhere = target
    if not found and elsewhere:
        raise SkillError(7, f"The {portfolio[0]} list is published on another site, which this skill does not read: {elsewhere}")
    if not found:
        raise SkillError(6, f"The {portfolio[0]} page lists no months: {portfolio[1]}")
    blocks = page.find("div.block")
    return sorted(found.values(), reverse=True), nil_periods(" ".join(base.words(b) for b in blocks) if blocks else base.words(page.root))


def month(value: str) -> date:
    text = value.strip()
    if match := re.fullmatch(r"(20\d\d)-(\d{1,2})", text):
        year, number = int(match[1]), int(match[2])
    else:
        match = re.fullmatch(r"([A-Za-z]+)[ -](20\d\d|\d\d)", text)
        number = (base.month_number(match[1]) if match else None) or 0
        year = int(match[2]) + (2000 if len(match[2]) == 2 else 0) if match else 0
    if not 1 <= number <= 12:
        raise SkillError(2, f"Not a month: {value!r}. Write it like 2026-10 or Oct-2026")
    return date(year, number, 1)


def following(day: date) -> date:
    return (day.replace(day=1) + timedelta(days=32)).replace(day=1)


def covers(day: date, weekly: bool, first: date, end: date) -> bool:
    """Whether a list falls in the months asked for. A weekly list belongs to a month if any of its seven days do."""
    return day < end and (day + timedelta(days=6) if weekly else day) >= first


def label_of(day: date, weekly: bool) -> str:
    return f"week of {day.isoformat()}" if weekly else named(day)


def named(day: date) -> str:
    return f"{day:%B} {day.year}"


def content(page: Any) -> list[Any]:
    """The page's content blocks. The menus outside them hold no report titles."""
    blocks = page.find("div.block")
    if not blocks:
        raise SkillError(6, "An MSD report list no longer has its content block")
    return blocks


def slashed(text: str) -> date | None:
    match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{2}|20\d\d)", text.replace(" ", ""))
    try:
        return date(int(match[3]) + (2000 if len(match[3]) == 2 else 0), int(match[2]), int(match[1])) if match else base.long_date(text)
    except ValueError:
        return None


def from_table(table: Any) -> list[dict[str, Any]]:
    """Rows of the older lists. Their columns are not always in the same order."""
    order: list[str] = []
    rows = []
    for cells in base.grid(table):
        folded = [base.plain(c) for c in cells]
        if "title" in folded:
            order = ["title" if c == "title" else "number" if "number" in c else "date" if "date" in c else "" for c in folded]
            continue
        if folded and folded[0].startswith("no reports") and not any(folded[1:]):
            continue  # "No reports were provided ..."
        if not any(folded) or len(set(folded)) == 1 and len(cells) > 1:
            continue  # a blank row, or a caption across the table
        if sorted(order) != ["date", "number", "title"] or len(cells) != 3:
            raise SkillError(6, "The columns of an MSD report list have changed")
        row = dict(zip(order, cells))
        if slashed(row["number"]) and row["date"].upper().startswith("REP"):  # one list has the two columns the wrong way round
            row["number"], row["date"] = row["date"], row["number"]
        rows.append({"day": slashed(row["date"]), "title": row["title"], "number": row["number"], "written": row["date"]})
    return rows


def from_headings(blocks: list[Any]) -> list[dict[str, Any]]:
    """The newer lists: a date line, then a title and a 'Report number:' line for each report on that date."""
    day, written, title, rows = None, "", None, []
    for node in (n for block in blocks for n in block.walk() if not isinstance(n, str) and re.fullmatch(r"h[2-6]|p|li", n.tag)):
        text = base.words(node)
        if not text:
            continue
        if re.fullmatch(r"(?:[a-z]+day,? )?\d{1,2} [a-z]+,? \d{4}", text, re.I):  # a heading on most lists, bold text on some
            day, written, title = base.long_date(text), text, None
        elif number := re.match(r"(?:report\s+)*report number\s*:?\s*(.*)$", text, re.I):
            rows.append({"day": day, "title": title, "number": number[1], "written": written})
            title = None
        elif number := re.match(r"(.+?)\s+report number\s*:\s*(\S.*)$", text, re.I):  # both in one paragraph
            rows.append({"day": day, "title": number[1], "number": number[2], "written": written})
            title = None
        else:
            title = text
    return rows


def read_list(url: str) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    """The reports on one list, what the page says about the list, and what could not be read."""
    blocks = content(base.fetch_page(url, HOSTS))
    text = " ".join(base.words(b) for b in blocks)
    tables = [t for b in blocks for t in b.walk() if not isinstance(t, str) and t.tag == "table"]
    rows = [r for t in tables for r in from_table(t)] if tables else from_headings(blocks)
    faults, good = [], []
    for row in rows:
        number = base.clean(row["number"] or "")
        row["number"] = number if re.search(r"\d", number) else None  # "N/A" is no number
        if not row["title"]:
            faults.append(f"A report numbered {number or 'unknown'} has no title on {url}")
            continue
        if row["day"] is None:
            faults.append(f"The date {row['written']!r} of {row['title'][:60]!r} could not be read")
        good.append(row)
    got = " ".join(r["number"] or "" for r in good)
    if missed := sorted({n for n in re.findall(r"REP/\d\d/\d+/\d+", text) if n not in got}):
        faults.append(f"Listed but not read on {url}: {', '.join(missed)}")
    nil = re.search(r"\b(?:no|nil) (?:reports?|aide.memoires?)\b(?:[. ]*$| (?:were |was )?(?:provided|received|sent|given)\b)", text, re.I)
    if not good and (faults or not nil):
        raise SkillError(6, f"No reports could be read from {url}")
    as_at = re.search(r"\bas at (\d{1,2} [A-Za-z]+ 20\d\d)", text)
    day = base.long_date(as_at[1]) if as_at else None
    return good, {"as_at": day.isoformat() if day else None, "disability": "to the Minister for Disability Issues" in text or "and the Minister for Disability Issues" in text}, faults


def reports(args: Any) -> Answer:
    listed = portfolios()
    chosen = [one(args.portfolio, listed)] if args.portfolio is not None else listed
    query = base.plain(args.query).split() if args.query is not None else []
    if args.query is not None and not query:
        raise SkillError(2, "--query needs a word to look for")
    since = month(args.since) if args.since else None
    wanted = month(args.month) if args.month else None
    warnings, faults, todo, newest, nil, unread = [], [], [], [], [], None
    for portfolio in chosen:
        try:
            found, none = pages(portfolio)
        except SkillError as exc:
            if exc.code not in (5, 6, 7) or args.portfolio is not None:
                raise
            if exc.code == 7:
                warnings.append(str(exc))
            else:  # one index that cannot be read does not hide the others
                unread = exc
                faults.append(f"{portfolio[0]} left out: {exc}")
            continue
        newest.append((found[0][0], portfolio[0]))
        first = wanted or since or found[0][0].replace(day=1)
        end = date.max if since else following(first)
        fits = [p for p in found if covers(p[0], p[1], first, end)]
        said = [n for n in none if covers(*n, first, end) or not (wanted or since) and n[0] >= end]
        nil += [{"portfolio": portfolio[0], "list": label_of(*n), "index_url": portfolio[1]} for n in said]
        if not fits and not said:
            warnings.append(f"{portfolio[0]}: no list for {named(first)}{' or later' if since else ''}. Its newest is {named(found[0][0])}")
        todo += [(portfolio[0], p, first, end) for p in fits]
    if not todo and nil and not faults:
        return Answer([], source_url=nil[0]["index_url"] if len(nil) == 1 else DIRECTORY, latest_data=max(newest)[0].strftime("%B %Y"), warnings=warnings,
                      notice=NOTICE, lists_read=[], reports_in_lists=0, no_reports=nil,
                      empty="MSD says it gave no reports: " + "; ".join(f"{n['portfolio']}, {n['list']}" for n in nil))
    if not todo and unread:
        raise unread
    if not todo:
        raise SkillError(2, "MSD has no list for that month. Newest: " + "; ".join(f"{name}, {named(day)}" for day, name in newest))
    if len(todo) > MAX_PAGES:
        raise SkillError(2, f"That needs {len(todo)} pages and the limit is {MAX_PAGES}. Use a later --since or one --portfolio")
    merged: dict[Any, dict[str, Any]] = {}
    read, mixed, strays, dates = [], [], [], []
    for name, (start, weekly, url), first, end in todo:
        label = label_of(start, weekly)
        try:
            rows, about, odd = read_list(url)
        except SkillError as exc:
            if exc.code not in (5, 6) or len(todo) == 1:
                raise
            faults.append(f"{name}, {label} left out: {exc}")
            continue
        faults += odd
        dates.append(start)
        if not rows:
            nil.append({"portfolio": name, "list": label, "index_url": url})
        read.append({"portfolio": name, "list": label, "reports": len(rows), "as_at": about["as_at"], "url": url})
        if about["disability"] and name != "Disability Issues":
            mixed.append(label)
        for i, row in enumerate(rows):
            inside = row["day"] and start <= row["day"] < (start + timedelta(days=7) if weekly else following(start))
            if weekly and inside and not first <= row["day"] < end:
                continue  # that week's days in the next or previous month
            if row["day"] and not inside:
                strays.append(f"{row['title'][:60]!r} as {row['written']} on the {label} list")
            hidden = bool(WITHHELD.match(row["title"]))
            key = (row["number"], base.plain(row["title"]), row["day"]) if row["number"] else (url, i)
            if key in merged:
                if name not in merged[key]["portfolios"]:
                    merged[key]["portfolios"].append(name)
                continue
            merged[key] = {"title": row["title"], "report_number": row["number"], "provided": row["day"].isoformat() if row["day"] else None,
                           "portfolios": [name], **({"title_withheld": True} if hidden else {}), "url": url}
    if not read:
        raise SkillError(6, f"None of the {len(todo)} lists could be read. {faults[0]}")
    rows = list(merged.values())
    if query:
        withheld = sum("title_withheld" in r for r in rows)
        rows = [r for r in rows if all(word in base.plain(f"{r['title']} {r['report_number'] or ''}") for word in query)]
        if withheld:
            warnings.append(f"{withheld} of the {len(merged)} reports in these lists have a withheld title, so a report on this subject could be among them")
    if nil and not query:
        warnings.append("MSD says it gave no reports: " + "; ".join(f"{n['portfolio']}, {n['list']}" for n in nil))
    if mixed:
        warnings.append(f"These lists also hold reports to the Minister for Disability Issues, not marked here: {', '.join(dict.fromkeys(mixed))}")
    if strays:
        warnings.append(f"MSD gives a date outside the list's own period, perhaps a typing error, for: {'; '.join(strays[:8])}{' and more' if len(strays) > 8 else ''}")
    rows.sort(key=lambda r: r["provided"] or "", reverse=True)
    return Answer(rows, source_url=read[0]["url"] if len(read) == 1 else DIRECTORY, latest_data=named(max(dates)),
                  warnings=warnings + faults, skipped=len(faults), notice=NOTICE, lists_read=read, reports_in_lists=len(merged), no_reports=nil,
                  empty="No listed title or number matches. The lists that were read are in lists_read")


def lists(args: Any) -> Answer:
    listed = portfolios()
    if args.portfolio is None:
        return Answer([{"portfolio": name, "index_url": url} for name, url in listed], source_url=DIRECTORY, latest_data=None)
    name, url = one(args.portfolio, listed)
    found, none = pages((name, url))
    rows = [(day, {"portfolio": name, "list": label_of(day, weekly), "url": link}) for day, weekly, link in found]
    rows += [(day, {"portfolio": name, "list": label_of(day, weekly), "url": url, "no_reports": True}) for day, weekly in none]
    rows.sort(key=lambda row: row[0], reverse=True)
    return Answer([row for _, row in rows], source_url=url, latest_data=named(rows[0][0]))


def build() -> ArgumentParser:
    parser = ArgumentParser(prog="cli.py", description="Reports MSD gave its ministers: titles, dates and numbers")
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("reports", help="reports in a month, or since a month")
    command.set_defaults(run=reports)
    command.add_argument("--portfolio", help="one portfolio, such as youth or 'child poverty'. Default: all")
    when = command.add_mutually_exclusive_group()
    when.add_argument("--month", help="month such as 2026-10. Default: the newest list of each portfolio")
    when.add_argument("--since", help="this month and every later one")
    command.add_argument("--query", help="words that must all be in the title or report number")
    command.add_argument("--json", action="store_true", help="machine-readable output")
    command = commands.add_parser("lists", help="portfolios, or every list published for one portfolio")
    command.set_defaults(run=lists)
    command.add_argument("--portfolio", help="one portfolio")
    command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build, skill=SKILL, source_url=DIRECTORY, publisher=PUBLISHER, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
