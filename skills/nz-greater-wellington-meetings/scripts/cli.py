#!/usr/bin/env python3
"""Greater Wellington Regional Council meetings, workshops, order papers and minutes."""
from __future__ import annotations

import html
import re
import sys
import unicodedata
from datetime import datetime
from urllib.parse import unquote, urlencode, urljoin, urlsplit

import library
from common import InputError, Parser, SourceChanged, fetch, finish, fold, guarded, number, words
from provenance import provenance

from nztime import NZ  # noqa: E402  (common puts lib/ on the path)

HOSTS = library.HOSTS
OWNER = "Greater Wellington Regional Council"
LICENCE = "Creative Commons Attribution 4.0 (CC BY 4.0) unless indicated otherwise; https://www.gw.govt.nz/your-council/legal/"
CALENDAR = "https://www.gw.govt.nz/your-region/events-and-meetings/"
PER_PAGE, MAX_PAGES = 10, 20
TYPES = {"minutes": "Minutes", "order-paper": "Order paper", "agenda": "Agenda"}
MEETING = re.compile(r"\b(?:council|committee|komiti|board|subcommittee|group|joint|statutory)\b.*|\b(?:meeting|hearing)s?\b", re.I)
WORKSHOP = re.compile(r"\bworkshop\b", re.I)
GOVERNANCE = re.compile(r"council|committee|komiti|board|management-group", re.I)
SHORT = {"frac": "finance risk", "cdem": "civil defence emergency management", "rtc": "regional transport committee",
         "wrlc": "wellington regional leadership committee", "wremc": "wellington region emergency management committee"}
MONTHS = "January February March April May June July August September October November December".split()
DATE = re.compile(r"(\d{1,2})(?:st|nd|rd|th)? (" + "|".join(m[:3] for m in MONTHS) + r")[a-z]* (\d{4})", re.I)
CAUTION = ("The council can move or cancel a meeting and add papers late. A cancelled meeting usually stays listed "
           "with CANCELLED in its title. Check the event page before travelling.")


def clean(fragment: str) -> str:
    fragment = re.sub(r"<i\b[^>]*>.*?</i>", "", fragment, flags=re.S)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split()).replace("open_in_new", "")


def names(value: str) -> str:
    """Comparable committee names: no accents or punctuation, and the council's own abbreviations spelt out."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c))
    spelt = " ".join(SHORT.get(w, w) for w in re.sub(r"[^\w]+", " ", fold(plain)).split())
    return " ".join(w for w in spelt.split() if w not in ("and", "the", "of"))


def committee(value: str | None):
    """A test for the words in order, so 'public transport' misses 'Public minutes of the Regional Transport'."""
    wanted = names(" ".join(words(value))) if value is not None else ""
    if value is not None and not wanted:
        raise InputError("--committee needs a word from the committee name")
    return lambda *texts: any(f" {wanted} " in f" {names(text)} " for text in texts) if wanted else True


def fields(block: str) -> dict:
    """Date, time, place and topics, which list entries and event pages mark up the same way."""
    stamp = re.search(r'blog-meta__item--date">.*?</li>', block, re.S)
    shown = re.search(r'sr-only">\w+day (\d{1,2})\w\w (\w+) (\d{4})</span>', stamp[0]) if stamp else None
    if not shown:
        raise ValueError("no date")
    when = datetime.strptime(" ".join(shown.groups()), "%d %B %Y")
    clock = re.search(r"\b(\d{1,2}):(\d\d) ?([AP]M)\b", stamp[0])
    starts = None
    if clock:
        time = datetime.strptime("{}:{} {}".format(*clock.groups()), "%I:%M %p")
        starts = when.replace(hour=time.hour, minute=time.minute, tzinfo=NZ).isoformat()
    place = re.search(r'blog-meta__item--address">.*?</li>', block, re.S)
    return {"date": when.date().isoformat(), "starts": starts,
            "location": re.sub(r"^Location ", "", clean(place[0].split(">", 1)[1])) if place else None,
            "topics": [clean(t) for t in re.findall(r'\?topics=[^"]*"[^>]*>(.*?)</a>', block, re.S)]}


def kind(title: str, slugs: str) -> str:
    if WORKSHOP.search(title) and (MEETING.search(title) or GOVERNANCE.search(slugs)):
        return "workshop"
    return "meeting" if MEETING.search(title) or GOVERNANCE.search(slugs) else "other"


def entry(block: str) -> dict:
    head = re.search(r'<h2>\s*<a href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
    if not head or not clean(head[2]):
        raise ValueError("no title")
    title, url = clean(head[2]), urljoin(CALENDAR, html.unescape(head[1]))
    if not url.startswith(CALENDAR):
        raise ValueError("event link leaves the calendar")
    found = fields(block)
    slugs = " ".join(re.findall(r'\?topics=([^"]*)"', block))
    return {"title": title, "kind": kind(title, slugs), "cancelled": bool(re.search(r"\bcancell?ed\b", title, re.I)),
            "postponed": bool(re.search(r"\bpostponed\b", title, re.I)), **found, "url": url}


def page(base: str, start: int) -> tuple[list[dict], int, bool, str]:
    url = base + ("&" if "?" in base else "?") + urlencode({"start": start})
    text = fetch(url, HOSTS, 3_000_000).decode("utf-8")
    blocks = re.findall(r'<article class="article-summary.*?</article>', text, re.S)
    if "Archive - Calendar" not in text and "events-and-meetings" not in text or not text.rstrip().endswith("</html>"):
        raise SourceChanged("the calendar page is incomplete or no longer a calendar")
    if not blocks and "Archive - Calendar" not in text and "<title>Calendar" not in text:
        raise SourceChanged("the empty page does not identify itself as the calendar")
    good, bad = [], 0
    for block in blocks:
        try:
            good.append(entry(block))
        except ValueError:
            bad += 1
    if blocks and not good:
        raise SourceChanged("no calendar entry could be read")
    more = "pagination__next" in text
    if more and len(blocks) != PER_PAGE:
        raise SourceChanged(f"a full calendar page held {len(blocks)} entries instead of {PER_PAGE}")
    if not blocks and start == 0 and "article-summary" in text:
        raise SourceChanged("the calendar entries have a new layout")
    return good, bad, more, url


def walk(base: str, keep, want: int) -> tuple[list[dict], dict]:
    """Read pages until enough entries match. Same-day entries can swap between pages and hide one another,
    so a page that repeats an entry is checked against an overlapping page."""
    seen: dict[str, dict] = {}
    skipped = hidden = expected = 0
    more, source = True, None
    for number_ in range(MAX_PAGES):
        start = number_ * PER_PAGE
        rows, bad, more, url = page(base, start)
        source = source or url
        if not rows and number_:
            raise SourceChanged("a later calendar page came back empty")
        skipped, expected = skipped + bad, expected + len(rows)
        seen.update((r["url"], r) for r in rows)
        if len(seen) + hidden < expected and start:
            seen.update((r["url"], r) for r in page(base, start - PER_PAGE // 2)[0])
            hidden = max(0, expected - len(seen))
        # One match past the limit shows whether anything was left out.
        if not more or sum(map(keep, seen.values())) > want:
            break
    matched = [r for r in seen.values() if keep(r)]
    dates = [r["date"] for r in seen.values()]
    return matched, {"source_url": source, "calendar_entries_read": len(seen), "read_from": min(dates, default=None),
                     "read_to": max(dates, default=None), "skipped_count": skipped, "possibly_hidden": hidden,
                     "calendar_read_to_end": not more}


def meetings(args) -> tuple[list[dict], dict]:
    named = committee(args.committee)
    if args.month is not None:
        if not re.fullmatch(r"20[12]\d-(0[1-9]|1[0-2])", args.month):
            raise InputError("--month must look like 2026-11")
        base = f"{CALENDAR}archive/{args.month[:4]}/{int(args.month[5:])}/"
    else:
        base = f"{CALENDAR}?date-range={'past' if args.past else 'future'}-dates"

    def keep(row: dict) -> bool:
        return (row["kind"] != "other" if args.kind == "all" else row["kind"] == args.kind) and named(row["title"], *row["topics"])

    rows, read = walk(base, keep, 1000 if args.month else args.limit)
    if args.month and any(r["date"][:7] != args.month for r in rows):
        raise SourceChanged("the month page listed another month")
    rows.sort(key=lambda r: (r["date"], r["starts"] or ""), reverse=args.past)
    meta = provenance(read.pop("source_url"), OWNER, licence=LICENCE, latest_data=None)
    meta |= read | {"returned": min(len(rows), args.limit), "time_zone": "Pacific/Auckland",
                    "complete": read["calendar_read_to_end"] and not read["skipped_count"] and not read["possibly_hidden"]
                    and len(rows) <= args.limit, "caution": CAUTION}
    notes = []
    if len(rows) > args.limit:
        notes.append("More entries match; raise --limit.")
    elif not read["calendar_read_to_end"]:
        notes.append(f"Only calendar entries from {read['read_from']} to {read['read_to']} were read; use --month for others.")
    if not rows:
        notes.append("No matching entry in the calendar pages read.")
    if read["skipped_count"] or read["possibly_hidden"]:
        notes.append("Some calendar entries could not be read or may be hidden by the site's paging; check the source page.")
    if notes:
        meta["note"] = " ".join(notes)
    return rows[:args.limit], meta


def event_url(value: str) -> str:
    url = value if value.startswith("https://") else CALENDAR + value.strip("/") + "/"
    parts = urlsplit(url)
    if parts.hostname != "www.gw.govt.nz" or not re.fullmatch(r"/your-region/events-and-meetings/[\w%-]+/?", parts.path):
        raise InputError("give an event page address or its last part, for example council-meeting-38")
    return f"https://www.gw.govt.nz{parts.path.rstrip('/')}/"


def meeting(args) -> tuple[list[dict], dict]:
    url = event_url(args.page)
    text = fetch(url, HOSTS, 3_000_000).decode("utf-8")
    body = re.search(r'article--event">(.*?)(?:<aside|</html>)', text, re.S)
    title = re.search(r"<h1[^>]*>(.*?)</h1>", text, re.S)
    if not body or not title:
        raise SourceChanged("the event page layout has changed")
    try:
        found = fields(body[1])
    except ValueError as exc:
        raise SourceChanged(f"the event page has {exc}") from None
    documents, unread, bad_dates = [], 0, 0
    blocks = body[1].split('<div class="document-link">')
    for block in blocks[1:]:
        name = re.search(r"document-link__heading\">(.*?)</h3>", block, re.S)
        file = re.search(r'<a href="([^"]+)"[^>]*btn-download">(.*?)</a>', block, re.S)
        out = re.search(r"Published <span[^>]*>\s*(\d{1,2} \w{3} \d{4})", block)
        if not name or not file:
            unread += 1
            continue
        try:
            file_url = library.link(html.unescape(file[1]))
        except ValueError:
            unread += 1
            continue
        try:
            published = datetime.strptime(out[1], "%d %b %Y").date().isoformat() if out else None
        except ValueError:
            published = None
            bad_dates += 1
        documents.append({"title": clean(name[1]), "file_url": file_url, "published": published,
                          "file": re.sub(r"^Download now ?\(?|\)$", "", clean(file[2])) or None})
    content = blocks[0].split('content-element__content">', 1)
    links = [{"text": clean(t), "url": html.unescape(u)} for u, t in
             re.findall(r'<a\b[^>]*href="(https://[^"]+)"[^>]*>(.*?)</a>', body[1].split('blog-meta--tags', 1)[-1], re.S)
             if re.search(r"youtu|vimeo|teams\.microsoft|zoom", urlsplit(u).hostname or "")]
    updated = re.search(r"Updated (\w+ \d{1,2}, \d{4} at \d{1,2}:\d\d [AP]M)", clean(body[1]))
    try:
        changed = datetime.strptime(updated[1], "%B %d, %Y at %I:%M %p").replace(tzinfo=NZ).isoformat() if updated else None
    except ValueError:
        changed = None
        bad_dates += 1
    name = clean(title[1])
    slugs = " ".join(re.findall(r'\?topics=([^"]*)"', body[1]))
    row = {"title": name, "kind": kind(name, slugs), "cancelled": bool(re.search(r"\bcancell?ed\b", name, re.I)),
           "postponed": bool(re.search(r"\bpostponed\b", name, re.I)), **found,
           "details": clean(content[1]) if len(content) == 2 else None, "video_or_online_links": links,
           "documents": documents, "url": url}
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=changed)
    meta |= {"page_updated": changed, "documents_unread": unread, "complete": not unread and not bad_dates,
             "time_zone": "Pacific/Auckland", "caution": CAUTION}
    if unread or bad_dates:
        meta["note"] = f"Some attachments or dates were unreadable ({unread} documents, {bad_dates} dates). Check the event page."
    elif not documents:
        meta["note"] = "This event page has no documents attached. Try the documents command, which searches the library."
    return [row], meta


def meeting_date(title: str) -> str | None:
    found = {tuple(m) for m in DATE.findall(title)}
    if len(found) != 1:
        return None
    day, month, year = found.pop()
    number_ = [m[:3].casefold() for m in MONTHS].index(month.casefold()) + 1
    try:
        return datetime(int(year), number_, int(day)).date().isoformat()
    except ValueError:
        return None


def file_date(row: dict) -> str | None:
    """The library sometimes mistypes a date or attaches one meeting's file to another meeting's title."""
    name = unquote(urlsplit(row["file_url"] or "").path.rsplit("/", 1)[-1])
    return meeting_date(re.sub(r"[-_]+", " ", name))


def documents(args) -> tuple[list[dict], dict]:
    named = committee(args.committee)
    since = library.day(args.since) if args.since is not None else None
    until = library.day(args.until) if args.until is not None else None
    wanted = library.day(args.meeting_date) if args.meeting_date is not None else None
    filters = [("categories[]", TYPES[args.type])]

    def keep(row: dict) -> bool:
        return named(row["title"]) and (not wanted or wanted in (meeting_date(row["title"]), file_date(row)))

    rows, read = library.read(filters, since, until, args.limit, keep)
    result = []
    for row in rows:
        shown = {"title": row["title"], "meeting_date": meeting_date(row["title"])}
        if args.type == "minutes":
            state = re.search(r"\b(un)?confirmed\b", row["title"], re.I)
            shown["minutes_status"] = state[0].lower() if state else None
        named = file_date(row)
        if named and shown["meeting_date"] and named != shown["meeting_date"]:
            shown["check"] = f"The file name gives another date, {named}. The title or the attached file may be wrong; open it."
        result.append(shown | {k: row[k] for k in ("published", "page_url", "file_url", "file_type", "file_size")})
    meta = provenance(read.pop("source_url"), OWNER, licence=LICENCE,
                      latest_data=max((r["published"] for r in rows), default=None))
    meta |= {"document_type": TYPES[args.type]} | read
    notes = []
    if not rows:
        notes.append("No matching document. Papers are sometimes filed under another type, or attached only to the event page.")
    elif not read["complete"]:
        notes.append("Newest first; older or further documents may match. Raise --limit or set --to.")
    if wanted:
        notes.append("Matched on the date in each title or file name; a few state no full date and cannot match.")
    if read["skipped_count"]:
        notes.append(f"{read['skipped_count']} documents in the answer could not be read.")
    if notes:
        meta["note"] = " ".join(notes)
    return result, meta


def build(argv: list[str]) -> tuple[list[dict], dict]:
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    many = sub.add_parser("meetings", help="dated meetings and workshops from the council calendar")
    when = many.add_mutually_exclusive_group()
    when.add_argument("--past", action="store_true", help="newest past meetings first, instead of upcoming ones")
    when.add_argument("--month", help="every meeting in one month, YYYY-MM")
    many.add_argument("--committee", help="words from the committee name, for example 'public transport' or FRAC")
    many.add_argument("--kind", choices=["all", "meeting", "workshop"], default="all")
    many.add_argument("--limit", type=number(1, 100), default=20)
    one = sub.add_parser("meeting", help="one event page: time, place, papers and recording link")
    one.add_argument("page", help="the url from meetings, or its last part")
    docs = sub.add_parser("documents", help="published minutes, order papers or workshop agendas, newest first")
    docs.add_argument("--type", choices=list(TYPES), required=True)
    docs.add_argument("--committee", help="words from the committee name in the document title")
    docs.add_argument("--meeting-date", help="date of the meeting, YYYY-MM-DD")
    docs.add_argument("--from", dest="since", help="earliest publication date, YYYY-MM-DD")
    docs.add_argument("--to", dest="until", help="latest publication date, YYYY-MM-DD")
    docs.add_argument("--limit", type=number(1, 200), default=20)
    for command in (many, one, docs):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    return {"meetings": meetings, "meeting": meeting, "documents": documents}[args.command](args)


def run(argv: list[str]) -> dict:
    return guarded(argv, build, CALENDAR, OWNER, LICENCE)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    return finish(run(argv), "--json" in argv)


if __name__ == "__main__":
    raise SystemExit(main())
