#!/usr/bin/env python3
"""The New Zealand House's Order Paper, weekly business statement and daily progress record."""
from __future__ import annotations

from datetime import date, datetime
import re
import sys

import order_paper
from source import Invalid, Parser, Source, add_json, clean, day, emit, has, plain, today, within, words

HOST = "www.parliament.nz"
BASE = "https://www.parliament.nz/en/pb/"
SOURCE = Source(BASE + "order-paper-questions/", "New Zealand Parliament (Office of the Clerk)", {HOST},
                "CC BY 4.0, https://www.parliament.nz/Copyright")
KINDS = {
    "order-paper": ("order-paper-questions/order-paper", r"/en/pb/order-paper-questions/order-paper/document/[\w-]+/[\w-]+/?"),
    "statement": ("order-paper-questions/business-statement/", r"/en/pb/order-paper-questions/business-statement/document/[\w-]+/[\w-]+/?"),
    "progress": ("daily-progress-in-the-house/", r"/en/pb/daily-progress-in-the-house/daily-progress[\w-]+/"),
}
SECTIONS = {"government": "Government", "private": "Private and local", "members": "Members", "extended": "Extended sitting"}
PLANNED = ("An Order Paper lists business that may be reached, usually only the first few orders. It does not record "
           "what happened: use progress for that.")
STATEMENT = "An informal indication of what the Government intends to put before the House, given by the Leader of the House."
RECORD = "The Clerk's short record of completed business. It is updated during a sitting day, so today's can be unfinished."


def listing(kind: str, page: int = 1) -> tuple[list[dict], int, int, list[str]]:
    """(entries newest first, total documents, pages, unreadable rows) of one page of an archive."""
    path, pattern = KINDS[kind]
    url = BASE + path + (f"?page={page}" if page > 1 else "")
    tree = SOURCE.page(url)
    shown = re.search(r"Displaying ([\d,]+) - ([\d,]+) of ([\d,]+)", words(tree.root))
    if not shown:
        raise ValueError("no document count in the listing")
    first, last, total = (int(n.replace(",", "")) for n in shown.groups())
    if (first, last, total) == (0, 0, 0) and page == 1 and tree.find("table.table--list") and not within(tree.find("table.table--list")[0], "td"):
        return [], 0, 0, []
    entries, skipped = [], []
    for table in tree.find("table.table--list")[:1]:
        for row in within(table, "tr"):
            cells, links = within(row, "td"), within(row, "a")
            if len(cells) != 2 or not links:
                continue
            title, link = words(links[0]), links[0].get("href")
            when = day(title)
            if not when or not re.fullmatch(pattern, link):
                skipped.append(title or link)
                continue
            entries.append(dict(date=when, title=title, page_url=f"https://{HOST}{link}"))
    size = 10 if kind == "progress" else 20
    if first != (page - 1) * size + 1 or len(entries) + len(skipped) != last - first + 1 or not entries:
        raise ValueError(f"the listing shows {len(entries)} documents and says {first} to {last}")
    if any(a["date"] < b["date"] for a, b in zip(entries, entries[1:])):
        raise ValueError("the archive is no longer in descending sitting date order")
    return entries, total, -(-total // size), skipped


def find(kind: str, wanted: str | None) -> tuple[list[dict], dict]:
    """The documents for one date, or the newest. The archive is in date order, so few pages are read."""
    entries, _, pages, skipped = listing(kind)
    if not entries:
        return [], {}
    if wanted is None:
        if skipped:
            raise ValueError("cannot tell which document is newest: unreadable " + "; ".join(skipped))
        return [e for e in entries if e["date"] == entries[0]["date"]], {}
    low, high, page = 1, pages, 1
    after = before = None  # the nearest documents seen on either side
    while True:
        found = [e for e in entries if e["date"] == wanted]
        if found:
            return found, {}
        if skipped:
            raise ValueError("cannot confirm that nothing was published that day: unreadable " + "; ".join(skipped))
        after = min((e["date"] for e in entries if e["date"] > wanted), default=after)
        before = max((e["date"] for e in entries if e["date"] < wanted), default=before)
        if wanted > entries[0]["date"]:
            high = page - 1
        elif wanted < entries[-1]["date"]:
            low = page + 1
        else:
            low = high + 1  # the date falls between two documents of this page
        if low > high:
            return [], {k: v for k, v in (("last_before", before), ("next_after", after)) if v}
        page = (low + high) // 2
        entries, _, _, skipped = listing(kind, page)


def base_info(document: dict | None, wanted: str | None, near: dict, what: str) -> dict:
    now = today()
    info = dict(today_nz=now)
    if document is None:
        notice = f"No {what} is published for {wanted}. The House does not sit every day." if wanted else f"The {what} archive is empty."
        info.update(near, source_url=SOURCE.url, notice=notice)
        return info
    info.update(source_url=document["page_url"], latest_data=document["date"], sitting_date=document["date"],
                title=document["title"], is_today=document["date"] == now)
    if wanted is None and document["date"] != now:
        info["warning"] = (f"This is the newest {what}, for {document['date']}. None is published for today ({now}), "
                           + ("so \"next week\" in it is the week after that date." if what == "business statement"
                              else "so do not present it as today's business."))
    return info


def house_notice(tree) -> str | None:
    """What Parliament's site says at the top of the page about the next meeting."""
    shown = tree.find("span.house-session__text")
    return words(shown[0]) if shown else None


def agenda(args):
    if args.limit < 1:
        raise Invalid("--limit must be at least 1")
    documents, near = find("order-paper", args.date)
    if not documents:
        return [], base_info(None, args.date, near, "Order Paper")
    final = [d for d in documents if "final" in d["title"].casefold()]
    document = (final or documents)[0]
    tree = SOURCE.page(document["page_url"])
    files = sorted({a.get("href") for a in tree.find("a[href]") if a.get("href").startswith("/resource/")})
    if len(files) != 1:
        raise ValueError(f"{len(files)} Order Paper files on {document['page_url']}")
    paper = order_paper.parse(SOURCE.get(f"https://{HOST}{files[0]}", max_bytes=15_000_000))
    if day(paper["date"]) != document["date"]:
        raise ValueError(f"the file is for {paper['date']}, not {document['date']}")
    info = base_info(document, args.date, near, "Order Paper")
    info["source_url"] = f"https://{HOST}{files[0]}"
    orders = paper["orders"]
    if args.section:
        orders = [o for o in orders if o["section"].startswith(SECTIONS[args.section])]
    if args.find is not None:
        if not plain(args.find):
            raise Invalid("Give a word to find")
        orders = [o for o in orders if has(args.find, o["title"], o["in_charge"], o["bill_no"], *o["details"])]
    if not orders and paper["skipped"]:
        raise ValueError("cannot confirm that nothing matches: unreadable " + "; ".join(paper["skipped"]))
    info.update(page_url=document["page_url"], order_paper_no=paper["paper"], sitting_hours=paper["hours"],
                order_of_business=paper["business"], symbols=[f"{k} {v}" for k, v in paper["symbols"].items()],
                house_notice=house_notice(tree), total=len(orders), truncated=len(orders) > args.limit,
                skipped=paper["skipped"], notice=PLANNED)
    if len(documents) > 1:
        info["other_versions"] = [d["page_url"] for d in documents if d is not document]
    if not orders:
        info["notice"] = f"Nothing on this Order Paper matches. {len(paper['orders'])} orders were searched. " + PLANNED
    return orders[:args.limit], info


def dated_page(document):
    tree = SOURCE.page(document["page_url"])
    for heading in tree.find("h1"):
        stamp = day(words(heading))
        if stamp and stamp != document["date"]:
            raise ValueError(f"the page is dated {stamp}, not {document['date']}")
    return tree


def upcoming(args):
    documents, near = find("statement", args.date)
    if not documents:
        return [], base_info(None, args.date, near, "business statement")
    out = []
    for document in documents:
        tree = dated_page(document)
        body, = tree.find("div.body-text--pub") or tree.find("div.body-text")
        text = [line for p in within(body, "p") if (line := words(p))]
        lead = next((n for n, line in enumerate(text) if "made the following statement" in line), None)
        if not text or (lead is not None and lead + 1 >= len(text)):
            raise ValueError("no statement text on the page")
        speaker = re.sub(r"\s*,?\s*made the following statement.*", "", text[lead]) if lead is not None else None
        out.append(dict(date=document["date"], speaker=speaker and re.sub(r"\s+,", ",", speaker),
                        statement=text[(-1 if lead is None else lead) + 1:], url=document["page_url"]))
    info = base_info(documents[0], args.date, near, "business statement")
    info.update(house_notice=house_notice(tree), notice=STATEMENT)
    return out, info


def entries(node, depth: int = 0) -> list[str]:
    """Paragraphs and list items in order. Nested items start with a dash for each level."""
    out = []
    for child in node.children:
        if isinstance(child, str):
            if clean(child):
                out.append(clean(child))
        elif child.tag in ("ul", "ol"):
            for item in (c for c in child.children if not isinstance(c, str) and c.tag == "li"):
                nested = [c for c in item.children if not isinstance(c, str) and c.tag in ("ul", "ol")]
                rest = type(node)("div", {}, None)
                rest.children = [c for c in item.children if c not in nested]
                own = words(rest)
                if own:
                    out.append("- " * (depth + 1) + own)
                for one in nested:
                    out += entries_of(one, depth + 1)
        elif words(child):
            out.append(words(child))
    return out


def entries_of(node, depth: int) -> list[str]:
    holder = type(node)("div", {}, None)
    holder.children = [node]
    return entries(holder, depth)


def sections(body) -> list[dict]:
    """Each heading of the day with what is recorded beneath it."""
    out, current = [], None
    for child in body.children:
        if isinstance(child, str) and not clean(child):
            continue
        if not isinstance(child, str) and child.tag in ("h2", "h3", "h4"):
            if words(child):
                current = dict(heading=words(child), entries=[], bills=[])
                out.append(current)
            continue
        if not isinstance(child, str) and "related-links" in child.classes():
            continue
        holder = type(body)("div", {}, None)
        holder.children = [child]
        found = entries(holder)
        if not found:
            continue
        if current is None:
            current = dict(heading=None, entries=[], bills=[])
            out.append(current)
        current["entries"] += found
        for link in ([] if isinstance(child, str) else within(child, "a")):
            if "/bills" in link.get("href") or "bills." in link.get("href"):
                bill = dict(title=words(link), url=link.get("href"))
                if bill["title"] and bill not in current["bills"]:
                    current["bills"].append(bill)
    return out


def progress(args):
    documents, near = find("progress", args.date)
    if not documents:
        return [], base_info(None, args.date, near, "daily progress record")
    document = documents[0]
    tree = dated_page(document)
    bodies = [b for b in tree.find("div.body-text") if within(b, "h3") or within(b, "h2")]
    if not bodies:
        raise ValueError("no headings in the daily progress record")
    found = [s for s in sections(bodies[0]) if s["entries"] or not s["heading"].startswith("Order Paper")]
    if not any(s["entries"] for s in found):
        raise ValueError("the daily progress record is blank")
    updated = re.search(r"Last updated: (\d+ \w+ \d{4})", words(tree.root))
    info = base_info(document, args.date, near, "daily progress record")
    info.update(updated=day(updated[1]) if updated else None, house_notice=house_notice(tree), notice=RECORD)
    return found, info


def sittings(args):
    if args.page < 1:
        raise Invalid("--page starts at 1")
    found, total, pages, skipped = [], 0, 0, []
    if args.page > 1:
        _, total, pages, _ = listing(args.type)
        if args.page > pages:
            raise Invalid(f"--page must be between 1 and {pages}")
    found, total, pages, skipped = listing(args.type, args.page)
    return found, dict(source_url=SOURCE.url, latest_data=found[0]["date"] if found else None, total=total, page=args.page, pages=pages,
                       next_page=args.page + 1 if args.page < pages else None, skipped=skipped, today_nz=today())


def iso(value: str) -> str:
    if value == "today":
        return today()
    try:
        return date.fromisoformat(value).isoformat() if re.fullmatch(r"\d{4}-\d\d-\d\d", value) else datetime.strptime("", "x")
    except ValueError:
        raise Invalid("--date is a New Zealand date such as 2026-09-23, or today") from None


def show(row):
    if "statement" in row:
        print(row["date"], row["speaker"] or "")
        print("\n".join(row["statement"]))
    elif "entries" in row:
        print(f"\n{row['heading'] or ''}")
        print("\n".join("  " + e for e in row["entries"]))
    elif "page_url" in row:
        print(row["date"], row["title"], row["page_url"])
    else:
        note = "" if row["available_for_debate"] else " [not available for debate]"
        print(f"{row['section']} {row['order'] or '-'}: {row['title']} ({row['bill_no'] or 'no bill number'}){note}")
        print("   ", " | ".join(filter(None, [row["stage"], row["in_charge"], row["debate_time"], *row["details"]])))


def build() -> Parser:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    orders = sub.add_parser("agenda", help="the Order Paper: what is scheduled for a sitting day")
    orders.add_argument("--find", metavar="TEXT", help="words in a bill title, person, committee or bill number")
    orders.add_argument("--section", choices=SECTIONS, help="one group of orders")
    orders.add_argument("--limit", type=int, default=20, help="most orders to return (default 20)")
    coming = sub.add_parser("upcoming", help="the Government's statement of next week's business")
    done = sub.add_parser("progress", help="what the House did on a sitting day")
    for command in (orders, coming, done):
        command.add_argument("--date", type=iso, metavar="YYYY-MM-DD", help="exact date or today, newest when omitted")
    dates = sub.add_parser("sittings", help="list the dates that have a document")
    dates.add_argument("--type", choices=KINDS, default="progress")
    dates.add_argument("--page", type=int, default=1)
    for command, call in ((orders, agenda), (coming, upcoming), (done, progress), (dates, sittings)):
        command.set_defaults(call=call)
    add_json(orders, coming, done, dates)
    return parser


def lookup(argv):
    return SOURCE.run(argv, build())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    return emit(lookup(argv), "--json" in argv, show)


if __name__ == "__main__":
    raise SystemExit(main())
