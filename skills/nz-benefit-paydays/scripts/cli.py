#!/usr/bin/env python3
"""When New Zealand benefits and pensions are paid, with the dates moved for public holidays."""
from __future__ import annotations

import argparse
import re
from datetime import date, datetime, timedelta
from typing import Any

import dom
import msd
import winews
from runtime import NZ, InputError, Parser, SourceChanged, fetch, nzfetch, run

PAYMENTS = {"nz-super": "/eligibility/seniors/superannuation/payment-dates",
            "veterans-pension": "/eligibility/seniors/veterans-pension/payment-dates"}
MAP_HOSTS = ("map.workandincome.govt.nz",)
MAP_URL = "https://map.workandincome.govt.nz/map/deskfile/calendars/fortnightly-paydays.html"
PUBLISHER = "Work and Income, Ministry of Social Development"
RECENT = timedelta(days=120)
MONTHS = "January February March April May June July August September October November December".split()
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
DAY = re.compile(rf"\b({'|'.join(DAYS)})\s+(\d{{1,2}})\s+({'|'.join(MONTHS)})(?:\s+(20\d\d))?\b")
ANY_DATE = re.compile(rf"\b(\d{{1,2}})\s+({'|'.join(MONTHS)})(?:\s+(20\d\d))?\b")
NOTICE = re.compile(r"when you.ll be paid|\bpay(?:ment)? dates\b|\bpayments? and (?:office )?closures\b", re.I)
NOT_FINAL = ("Work and Income can still move a pay day that falls near a public holiday. It usually says so only a few "
             "weeks ahead.")


def today() -> date:
    return datetime.now(NZ).date()


def resolve(found: re.Match, published: date) -> date:
    """The date meant by "Tuesday 5 January" in a notice, from its weekday and when the notice came out."""
    weekday, day, month, stated = found.groups()
    fits = []
    for year in [int(stated)] if stated else range(published.year - 1, published.year + 2):
        try:
            when = date(year, MONTHS.index(month) + 1, int(day))
        except ValueError:
            continue
        if DAYS[when.weekday()] == weekday and published - timedelta(days=14) <= when <= published + timedelta(days=330):
            fits.append(when)
    if len(fits) != 1:
        raise ValueError(f"{found[0]!r} does not fit the calendar near {published.isoformat()}")
    return fits[0]


def parts(page: msd.Page) -> dict[str, list]:
    """The notice's blocks sorted into pay dates, closures and income declaration, whatever their heading level."""
    found: dict[str, list] = {"payments": [], "closures": [], "declare": []}
    current = None
    for section in page.sections():
        heading = section["heading"] or ""
        own = ("declare" if re.search(r"declar", heading, re.I)
               else "closures" if re.search(r"\boffices?\b|operating hours|service centres|contact centres", heading, re.I)
               else "other" if re.search(r"mymsd|service express|online", heading, re.I)
               else "payments" if re.search(r"payment dates|pay dates", heading, re.I) else None)
        if own or section["level"] <= 2:
            current = own
        if current in found:
            if section["heading"] and (section["level"] > 2 or current == "closures"):
                found[current].append(("p", heading, dom.Node("p", {})))
            found[current] += section["blocks"]
    return found


def moves(blocks: list, published: date) -> tuple[list[dict[str, str]], list[str], list[dict]]:
    """Pay days that move, pay days stated not to move, and lines that could not be read."""
    moved, same, odd = [], [], []

    def add(first: re.Match, second: re.Match) -> None:
        regular, new = resolve(first, published), resolve(second, published)
        if regular == new or abs((new - regular).days) > 7:
            raise ValueError(f"{first[0]} to {second[0]} is not a believable change")
        moved.append({"regular_payday": regular.isoformat(), "published_new_payday": new.isoformat()})

    for tag, text, node in blocks:
        if tag == "table":
            for cells in dom.rows(node):
                if cells[0].lower().startswith("if you normally"):
                    continue
                try:
                    first = DAY.search(cells[0])
                    if len(cells) != 2 or not first:
                        raise ValueError("unexpected row")
                    second = DAY.search(cells[1])
                    if second:
                        add(first, second)
                    elif re.search(r"no change", cells[1], re.I):
                        same.append(resolve(first, published).isoformat())
                    else:
                        raise ValueError(f"unexpected new pay day {cells[1]!r}")
                except ValueError as exc:
                    odd.append({"record": " | ".join(cells)[:120], "reason": str(exc)})
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            found = list(DAY.finditer(sentence))
            if len(found) == 2 and re.search(r"paid|payment", sentence, re.I) and re.search(r"early|available|instead", sentence, re.I):
                try:
                    add(*found)
                except ValueError as exc:
                    odd.append({"record": sentence[:120], "reason": str(exc)})
    return moved, same, odd


def notice(card: dict[str, Any]) -> tuple[dict[str, Any], list[dict]]:
    page = winews.article(card["url"])
    blocks = parts(page)
    if not blocks["payments"]:
        raise SourceChanged("the notice has no payment dates section")
    moved, same, odd = moves(blocks["payments"], page.published)
    said = msd.lines(blocks["payments"])
    nothing = any(re.search(r"\bno changes? to payment", line, re.I) for line in said)
    if not (moved or same or nothing or odd):
        odd.append({"record": page.title, "reason": "the payment dates section could not be read as dates"})
    row = {"title": page.title, "published": page.published.isoformat(), "page_updated": page.updated, "moved": moved,
           "not_moved": same, "says_no_change": nothing and not moved, "payment_dates_text": said,
           "closures_text": msd.lines(blocks["closures"]), "declare_income_text": msd.lines(blocks["declare"]),
           "source_url": card["url"]}
    return row, odd


def last_date(row: dict[str, Any], card: dict[str, Any]) -> date:
    """The latest date the notice talks about, so that a notice still in force is not dropped."""
    published = date.fromisoformat(row["published"])
    dates = [published]
    dates += [date.fromisoformat(value) for move in row["moved"] for value in move.values()]
    text = " ".join([card["summary"] or "", *row["payment_dates_text"], *row["closures_text"], *row["declare_income_text"]])
    for day, month, stated in ANY_DATE.findall(text):
        for year in [int(stated)] if stated else [published.year, published.year + 1]:
            try:
                when = date(year, MONTHS.index(month) + 1, int(day))
            except ValueError:
                continue
            if published <= when <= published + timedelta(days=120):
                dates.append(when)
    return max(dates)


def notices(since: date | None) -> tuple[list[tuple[dict, dict]], list[dict], bool]:
    cards, skipped, complete = winews.listing(since)
    found = []
    for card in cards:
        if not NOTICE.search(f"{card['title']} {card['summary'] or ''}") or (since and card["published"] < since.isoformat()):
            continue
        try:
            row, odd = notice(card)
            found.append((row, card))
            skipped += odd
        except (nzfetch.FetchError, ValueError, KeyError) as exc:
            skipped.append({"record": card["title"], "reason": str(exc)[:200], "source_url": card["url"]})
    return found, skipped, complete and not skipped


def fortnightly(markup: str) -> tuple[dict[int, list[date]], list[dict], str | None]:
    """Published fortnightly paydays by year, the years that do not add up, and when the page was modified.

    Each year must hold the number of paydays it states, a fortnight apart. In 1999 the day moved from Wednesday to Tuesday.
    """
    root = dom.parse(markup)
    years: dict[int, list[date]] = {}
    odd: list[dict] = []
    for block in root.all("div"):
        heads = [child for child in block.children if isinstance(child, dom.Node) and child.tag == "h2"]
        if len(heads) != 1 or not re.fullmatch(r"(?:19|20)\d\d", heads[0].text()):
            continue
        year, dates = int(heads[0].text()), []
        for line in block.lines():
            month = re.fullmatch(rf"({'|'.join(MONTHS)})\s+(\d+(?:\s*\+\s*\d+)*)", line)
            if month:
                dates += [date(year, MONTHS.index(month[1]) + 1, int(day)) for day in re.findall(r"\d+", month[2])]
        count = re.search(r"The (\d+) fortnightly paydays", block.text())
        gaps = {(after - before).days for before, after in zip(dates, dates[1:])}
        if not count or int(count[1]) != len(dates) or not gaps <= ({14} if year >= 2000 else {13, 14}):
            odd.append({"record": f"paydays for {year}", "reason": "the dates do not match the number stated, or are not a fortnight apart"})
            continue
        years[year] = dates
    if not years:
        raise SourceChanged("no fortnightly paydays could be read")
    modified = next((m.attrs.get("content") for m in root.all("meta") if m.attrs.get("name") == "DC.Date.modified"), None)
    return years, odd, modified


def seniors(page: msd.Page) -> tuple[dict[int, dict[date, str | None]], list[dict]]:
    """The seniors page's own dates by year, each with any remark beside it, and the lines that could not be read.

    A year with an unreadable line is left out, so that its dates come from the policy guide's calendar instead.
    """
    found: dict[int, dict[date, str | None]] = {}
    odd: list[dict] = []
    year = None
    for tag, text, node in page.blocks:
        if tag == "h2":
            heading = re.fullmatch(r"(20\d\d) payment dates", text)
            year = int(heading[1]) if heading else None
        elif tag == "table" and year:
            for row in node.all("tr"):
                cells = [cell for cell in row.children if isinstance(cell, dom.Node) and cell.tag in ("td", "th")]
                if len(cells) != 2 or cells[0].text() not in MONTHS:
                    continue
                for line in cells[1].lines():
                    entry = re.fullmatch(r"Tuesday (\d{1,2})\s*(?:\((.+)\))?", line)
                    try:
                        when = date(year, MONTHS.index(cells[0].text()) + 1, int(entry[1])) if entry else None
                    except ValueError:
                        when = None
                    if when and when.weekday() == 1:
                        found.setdefault(year, {})[when] = entry[2]
                    else:
                        odd.append({"record": f"{cells[0].text()} {year}: {line}"[:120], "year": year,
                                    "reason": "unreadable payment date, so this year's dates come from the policy guide's calendar"})
    if not found:
        raise SourceChanged("the payment date table was not found")
    return {y: dates for y, dates in found.items() if all(bad["year"] != y for bad in odd)}, odd


def schedule(payment: str, years: list[int] | None, since: date | None) -> tuple[list[dict], dict]:
    """Regular paydays with any published move, and what was read to know it."""
    calendar, odd, modified = fortnightly(fetch(MAP_URL, MAP_HOSTS))
    if years and any(bad["record"].endswith(str(years[0])) for bad in odd):
        raise SourceChanged(f"the paydays for {years[0]} do not match the number stated, or are not a fortnight apart")
    if years and years[0] not in calendar:
        raise InputError(f"No paydays published for {years[0]}. Published years: {min(calendar)} to {max(calendar)}")
    page = msd.get(PAYMENTS[payment])
    own, unread = seniors(page)
    extra: dict[str, Any] = {"payment": payment, "calendar_ends": max(calendar[max(calendar)]).isoformat(),
                             "skipped": [] if years else [bad for bad in odd if int(bad["record"][-4:]) >= today().year], "notes": [],
                             "source_url": page.url, "latest_data": page.updated,
                             "sources": [{"url": page.url, "updated": page.updated}, {"url": MAP_URL, "updated": modified}]}
    extra["skipped"] += [{k: bad[k] for k in ("record", "reason")} for bad in unread if bad["year"] in (years or calendar)]
    current = [y for y in years or calendar if y >= today().year]
    changes: dict[str, tuple[str, str]] = {}
    extra["holiday_notices_checked"] = bool(current)
    if current:
        try:
            read, skipped, complete = notices(since)
            extra["skipped"] += skipped
            if not complete:
                extra["holiday_notices_checked"] = False
                extra["notes"].append(f"Holiday notices since {since} were not fully checked. A pay day may have moved.")
                extra["partial"] = True
            for row, _card in read:
                extra["sources"].append({"url": row["source_url"], "updated": row["page_updated"]})
                extra["latest_data"] = max(extra["latest_data"], row["page_updated"])
                for move in row["moved"]:  # newest notice first, and the newest one that names a pay day counts
                    changes.setdefault(move["regular_payday"], (move["published_new_payday"], row["source_url"]))
        except (nzfetch.FetchError, ValueError) as exc:
            extra.update(holiday_notices_checked=False)
            extra["skipped"].append({"record": "all holiday notices", "reason": str(exc)[:200], "source_url": winews.NEWS})
            extra["notes"].append("The holiday notices could not be read, so a pay day may have been moved without it showing here.")
        extra["notes"].append(NOT_FINAL)
    rows = []
    for year in years or sorted(calendar):
        listed = own.get(year)
        if listed and sorted(listed) != calendar[year]:
            extra["partial"] = True
            extra["notes"].append(f"Work and Income's two calendars for {year} do not list the same dates. Check with them.")
        for when in sorted(listed) if listed else calendar[year]:
            new, where = changes.get(when.isoformat(), (None, None))
            remark = listed[when] if listed else None
            early = ANY_DATE.search(remark or "")
            if early and not new and re.search(r"\bpaid\b", remark or ""):
                moved = date(year, MONTHS.index(early[2]) + 1, int(early[1]))
                if 0 < abs((moved - when).days) <= 7:
                    new, where = moved.isoformat(), page.url
            rows.append({"regular_payday": when.isoformat(), "weekday": DAYS[when.weekday()], "published_new_payday": new,
                         "new_weekday": DAYS[date.fromisoformat(new).weekday()] if new else None, "remark": remark,
                         "change_source": where, "calendar_source": page.url if listed else MAP_URL})
    if years and not current:
        extra["notes"].append(f"Regular dates only. Pay days moved for holidays in {years[0]} were not looked up"
                              + ("." if years[0] not in own else ", other than those the page itself marks."))
    return rows, extra


def paid(row: dict[str, Any]) -> date:
    return date.fromisoformat(row["published_new_payday"] or row["regular_payday"])


def answer(args) -> tuple[list[dict], dict]:
    now = today()
    if args.command == "changes":
        read, skipped, complete = notices(None if args.all else now - RECENT)
        rows = [row for row, card in read if args.all or last_date(row, card) >= now]
        extra: dict[str, Any] = {"source_url": winews.NEWS, "as_at": now.isoformat(), "skipped": skipped, "notes": [NOT_FINAL]}
        if not complete:
            if not rows:
                reason = skipped[0]["reason"] if skipped else "page limit reached"
                raise SourceChanged(f"Cannot rule out changes to pay days. The holiday notices are incomplete ({reason}).")
            extra.update(partial=True)
            extra["notes"].append("The holiday notices could not be read in full. Other changes may be missing.")
        if rows:
            extra["latest_data"] = max(row["page_updated"] for row in rows)
        elif not skipped:
            extra["notes"].append("No holiday notice in the news listing covers today or later.")
        return rows, extra
    if args.command == "calendar":
        year = args.year or now.year
        rows, extra = schedule(args.payment, [year], date(year - 1, 11, 1))
        extra["year"] = year
        return rows, extra
    rows, extra = schedule(args.payment, None, now - RECENT)
    extra["as_at"] = now.isoformat()
    ahead = [row for row in rows if paid(row) >= now]
    extra["notes"] += [f"The regular pay day of {row['regular_payday']} was already paid early, on {row['published_new_payday']}."
                       for row in rows if paid(row) < now <= date.fromisoformat(row["regular_payday"])]
    if not ahead:
        for bad in extra["skipped"]:
            if bad["record"].startswith("paydays for "):
                raise SourceChanged(f"{bad['record']}: {bad['reason']}")
    if len(ahead) < args.count:
        extra["partial"] = True
        extra["notes"].append(f"Only {len(ahead)} of {args.count} asked for: the published calendar ends on {extra['calendar_ends']}.")
    return ahead[:args.count], extra


def show(args, results: list[dict], meta: dict) -> None:
    def said(value: str) -> str:
        when = date.fromisoformat(value)
        return f"{DAYS[when.weekday()]} {when.day} {MONTHS[when.month - 1]} {when.year}"

    if args.command == "changes":
        for row in results:
            print(f"\n{row['title']} (updated {row['page_updated']})\n  {row['source_url']}")
            for move in row["moved"]:
                print(f"  Normally paid {said(move['regular_payday'])}: paid {said(move['published_new_payday'])}")
            for label, field in (("Payment dates", "payment_dates_text"), ("Closures", "closures_text"),
                                 ("Declaring income", "declare_income_text")):
                if row[field]:
                    print(f"  {label}\n" + "\n".join("    " + line for line in row[field]))
        return
    print(f"{'NZ Super' if args.payment == 'nz-super' else chr(86) + 'eteran' + chr(39) + 's Pension'} paydays")
    for row in results:
        new = row["published_new_payday"]
        print(f"  {said(row['regular_payday'])}" + (f": moved to {said(new)}" if new else ""))


def count(value: str) -> int:
    if not value.isdecimal() or not 1 <= int(value) <= 30:
        raise argparse.ArgumentTypeError("needs a whole number from 1 to 30")
    return int(value)


def year(value: str) -> int:
    if not re.fullmatch(r"(?:19|20)\d\d", value):
        raise argparse.ArgumentTypeError("needs a year such as 2027")
    return int(value)


def build() -> Parser:
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    ahead = commands.add_parser("next", help="the next fortnightly paydays", allow_abbrev=False)
    ahead.add_argument("--count", type=count, default=3, help="how many, 1 to 30 (default 3)")
    listed = commands.add_parser("calendar", help="every fortnightly payday in a year", allow_abbrev=False)
    listed.add_argument("--year", type=year, help="a published year (default this year)")
    for command in (ahead, listed):
        command.add_argument("--payment", choices=sorted(PAYMENTS), default="nz-super", help="which pension (default nz-super)")
    holidays = commands.add_parser("changes", help="pay days moved for public holidays, all benefits", allow_abbrev=False)
    holidays.add_argument("--all", action="store_true", help="every notice in the news listing, not only those still ahead")
    for command in (ahead, listed, holidays):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(build, answer, show, name="nz-benefit-paydays", source_url=msd.SITE + PAYMENTS["nz-super"], publisher=PUBLISHER,
               licence=msd.LICENCE, argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
