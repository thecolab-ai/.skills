#!/usr/bin/env python3
"""Find what the Ministry of Health has published: news, reports, OIA responses and advice sent to ministers."""
from email.utils import parsedate_to_datetime
import re
import sys
from urllib.parse import unquote, urljoin, urlsplit
import xml.etree.ElementTree as ET

import reader as r

HOST = "www.health.govt.nz"
BASE = "https://" + HOST
URL = BASE + "/information-releases"
SITEMAP = BASE + "/sitemap.xml"
OWNER = "Ministry of Health"
LICENCE = "CC BY 4.0 unless otherwise specified"
STREAMS = {"news": BASE + "/feeds/media-atom.xml", "publications": BASE + "/feeds/publications-atom.xml", "releases": URL}
KINDS = {"news": ["news item", "media releases", "media"], "publications": ["publication", "reports", "report"],
         "releases": ["information releases", "information-releases", "release", "oia"]}
FOLDERS = {"news": "news", "publications": "publications", "releases": "information-releases"}
MONTHS = "january february march april may june july august september october november december".split()
REGISTER = re.compile(r"advice-to-(?:the-)?((?:associate-)?minister.*?)-(" + "|".join(MONTHS) + r")-(20\d\d)(?:-\d)?")
NOTE = "Listing details and links only. Read the linked document before relying on what it says. Dates are NZ calendar dates."


def day(text):
    try:
        return r.long_date(text).isoformat()
    except ValueError:
        return None


def dates(node):
    """Labelled dates on a page or listing, such as publication date, last updated and response date."""
    found = {}
    for field in node.all(cls="date-field"):
        label = field.first(cls="field__label")
        value = field.first(cls="field__item")
        if label and value:
            found.setdefault(r.plain(label.text()).replace(" ", "_"), value.text())
    return found


def clip(text, most=600):
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0] + " ..."


def has(words, text):
    """Every word asked for starts some word of the text."""
    have = r.plain(text).split()
    have += [part for token in have if "/" in token for part in token.split("/")[1:]]
    return all(any(h.startswith(w) for h in have) for w in words)


# --- newest items ---------------------------------------------------------------------------------


def feed(kind, body):
    if b"<!ENTITY" in body:
        raise ValueError(f"The {kind} feed has unexpected markup.")
    root = ET.fromstring(body)
    out, bad = [], []
    items = root.findall("./channel/item")
    if not items:
        raise ValueError(f"The {kind} feed has no items.")
    for item in items:
        title, link = (r.tidy(item.findtext(k)) for k in ("title", "link"))
        about = r.html_tree(item.findtext("description") or "")
        issued = day(dates(about).get("publication_date", ""))
        prose = about.first(cls="prose")
        try:
            sent = parsedate_to_datetime(item.findtext("pubDate") or "").astimezone(r.nztime.NZ).date().isoformat()
        except (TypeError, ValueError):
            sent = None
        if not title or not link.startswith(BASE + "/") or not issued:
            bad.append(f"{kind}: {title or link or 'untitled item'}")
            continue
        out.append({"kind": kind, "title": title, "published": issued, "updated": None, "feed_date": sent,
                    "types": [], "summary": prose.text() if prose else "", "url": link})
    return out, bad


def listing(page):
    tree = r.html_tree(page)
    summary = tree.first(cls="view__summary")
    count = re.search(r"of ([\d,]+) results", summary.text() if summary else "")
    out, bad = [], []
    for item in tree.all("article", cls="list-item"):
        head = item.first("h2")
        link = head.first("a") if head else None
        title, href = (head.text(), link.attrs.get("href", "")) if link else ("", "")
        when = dates(item)
        issued = day(when.get("publication_date", ""))
        body = item.first(cls="field--name-body")
        if not title or not href.startswith("/information-releases/") or not issued:
            bad.append(f"releases: {title or 'untitled item'}")
            continue
        out.append({"kind": "releases", "title": title, "published": issued, "updated": day(when.get("last_updated", "")),
                    "feed_date": None, "types": [n.text() for n in item.all("li", cls="field--name-field-types")],
                    "summary": body.text() if body else "", "url": BASE + href})
    if not out and not bad:
        raise ValueError("No information releases were found on the listing page.")
    return out, bad, r.number(count[1]) if count else None


def recent(args, meta):
    kinds = [r.choose(args.kind, KINDS, "kind")] if args.kind else list(STREAMS)
    meta["source_url"] = STREAMS[kinds[0]] if args.kind else URL
    rows, skipped, windows, failure = [], [], {}, None
    for kind in kinds:
        try:
            if kind == "releases":
                got, bad, size = listing(r.fetch_page(URL, HOST))
            else:
                (got, bad), size = feed(kind, r.fetch(STREAMS[kind], HOST)), None
        except (r.nzfetch.FetchError, ValueError, ET.ParseError) as exc:
            failure = exc
            skipped.append(f"{kind}: {exc}")
            continue
        stamps = sorted(x["updated"] or x["published"] for x in got)
        windows[kind] = {"newest_items_read": len(got), "oldest": stamps[0] if stamps else None, "source_url": STREAMS[kind]}
        if size:
            windows[kind]["all_items_on_site"] = size
        rows += got
        skipped += bad
    if failure and not rows:
        raise failure if isinstance(failure, (r.nzfetch.FetchError, ValueError)) else ValueError(str(failure))
    meta["windows"] = windows
    if rows:
        meta["latest_data"] = max(x["updated"] or x["published"] for x in rows)
    words = r.plain(args.words and " ".join(args.words)).split()
    if args.words and not words:
        raise r.Invalid("Give a word to look for.")
    found = [x for x in rows if has(words, x["title"] + " " + x["summary"] + " " + " ".join(x["types"]))]
    for item in found:
        item["summary"] = clip(item["summary"])
    found.sort(key=lambda x: x["updated"] or x["published"], reverse=True)
    note = (NOTE + " Only the newest items of each kind are read (see windows), so no match here does not mean nothing was "
            "published. Use search for older items. feed_date is the date the feed gives, which can be weeks before publication.")
    return r.finish(meta, found, skipped, note, listed=len(rows))


# --- whole site by address ------------------------------------------------------------------------


def addresses(meta):
    meta["source_url"] = SITEMAP
    text = r.fetch(SITEMAP, HOST, most=8_000_000).decode("utf-8", "replace")
    if "</urlset>" not in text:
        raise ValueError("The sitemap was cut short.")
    out = []
    for loc, changed in re.findall(r"<url><loc>([^<]+)</loc>(?:<lastmod>([^<]+)</lastmod>)?", text):
        folder, _, slug = urlsplit(loc).path.strip("/").partition("/")
        kind = next((k for k, v in FOLDERS.items() if v == folder), None)
        if kind and slug:
            out.append((kind, unquote(slug), loc, changed))
    if len(out) < 500:
        raise ValueError(f"The sitemap lists only {len(out)} publications, far fewer than expected.")
    return out


def search(args, meta):
    kinds = [r.choose(args.kind, KINDS, "kind")] if args.kind else list(STREAMS)
    words = r.plain(" ".join(args.words)).split()
    if not words:
        raise r.Invalid("Give a word to look for.")
    if not 1 <= args.limit <= 100 or args.offset < 0:
        raise r.Invalid("--limit must be 1 to 100 and --offset 0 or more.")
    found = [x for x in addresses(meta) if x[0] in kinds and has(words, x[1])]
    found.sort(key=lambda x: (x[3], x[2]), reverse=True)
    if args.offset and args.offset >= len(found):
        raise r.Invalid(f"--offset {args.offset} is past the end: {len(found)} matches.")
    rows = [{"kind": kind, "name_from_address": slug.replace("-", " "), "last_modified": changed or None, "url": loc}
            for kind, slug, loc, changed in found[args.offset:args.offset + args.limit]]
    end = args.offset + len(rows)
    meta["latest_data"] = max((x["last_modified"] or "" for x in rows), default="") or "no matches"
    r.finish(meta, rows, [], NOTE + " Words are matched against page addresses, which are cut at about 100 characters and leave out "
             "macrons, not against document text. last_modified is when the page last changed (UTC), not when it was published: use show for that."
             + (f" Showing {args.offset + 1} to {end} of {len(found)}." if rows else ""))
    meta.update(matches=len(found), next_offset=end if end < len(found) else None)
    return rows


# --- one page -------------------------------------------------------------------------------------


def files(node):
    out, seen = [], set()
    for link in node.all("a"):
        href = link.attrs.get("href", "")
        if "/system/files/" not in href or href in seen:
            continue
        seen.add(href)
        kind, size = link.first(cls="file__type"), link.first(cls="file__size")
        name = re.sub(r" ?\( ?\w+, [\d.,]+ \w+ ?\)$", "", link.text())
        out.append({"name": name, "format": kind.text() if kind else href.rsplit(".", 1)[-1].lower(),
                    "size": size.text() if size else None, "url": urljoin(BASE, href)})
    return out


def elsewhere(node):
    """Links to other websites. Some reports are not held by the Ministry and are only linked to."""
    out = {}
    for link in node.all("a"):
        href = link.attrs.get("href", "")
        if href.startswith("http") and urlsplit(href).netloc != HOST:
            out.setdefault(href, link.text())
    return [{"name": name, "url": href} for href, name in out.items()]


def read(url):
    page = r.fetch_page(url, HOST)
    tree = r.html_tree(page)
    node, title = tree.first("article", cls="node--full"), tree.first("h1")
    if node is None or title is None:
        raise ValueError(f"The page layout at {url} has changed.")
    return title.text(), node, files(node), dates(node)


def show(args, meta):
    link = urlsplit(args.address if "//" in args.address else BASE + "/" + args.address.strip("/"))
    path = link.path.rstrip("/")
    if link.netloc != HOST or link.query or not re.fullmatch(r"/(news|publications|information-releases)/[^/]+", path):
        raise r.Invalid(f"Give the address of one news, publications or information-releases page on {HOST}.")
    url = meta["source_url"] = BASE + path
    try:
        title, node, documents, when = read(url)
    except r.nzfetch.UnexpectedReply as exc:
        if exc.status == 404:
            raise r.Invalid(f"There is no page at {url}") from exc
        raise
    prose = node.first(cls="prose")
    published = day(when.get("publication_date", ""))
    skipped = [] if published else [f"publication date {when.get('publication_date', 'missing')!r}"]
    kind = next(k for k, v in FOLDERS.items() if v == path.split("/")[1])
    row = {"kind": kind, "title": title, "published": published, "updated": day(when.get("last_updated", "")),
           "oia_response_date": day(when.get("response_date", "")), "summary": clip(prose.text(), 1500) if prose else "",
           "documents": documents, "other_sites": elsewhere(node), "url": url}
    if published:
        meta["published"] = published
    latest = row["updated"] or published
    if latest:
        meta["latest_data"] = latest
    r.finish(meta, [row], skipped, NOTE)
    return [row]


# --- advice to ministers --------------------------------------------------------------------------


def registers(meta):
    out = []
    for kind, slug, loc, _ in addresses(meta):
        match = REGISTER.fullmatch(slug)
        if kind == "releases" and match:
            out.append({"minister": match[1].replace("-", " ").replace(" hon ", ", Hon ").title().replace(" Of ", " of ").replace(" For ", " for "),
                        "month": f"{match[3]}-{MONTHS.index(match[2]) + 1:02d}", "url": loc})
    if not out:
        raise ValueError("No monthly advice registers were found in the sitemap.")
    return sorted(out, key=lambda x: (x["month"], x["minister"]), reverse=True)


def pick(rows, minister):
    if not minister:
        return rows
    wanted = r.plain(minister).split()
    names = sorted({x["minister"] for x in rows})
    exact = [n for n in names if r.plain(n) in (" ".join(wanted), "minister of " + " ".join(wanted), "minister for " + " ".join(wanted))]
    chosen = exact or [n for n in names if wanted and has(wanted, n)]
    if not chosen:
        raise r.Invalid(f"No minister matches {minister!r}. Published: {'; '.join(names)}.")
    return [x for x in rows if x["minister"] in chosen]


def advice_list(args, meta):
    rows = pick(registers(meta), args.minister)
    meta["latest_data"] = rows[0]["month"]
    if args.year:
        years = sorted({x["month"][:4] for x in rows})
        if str(args.year) not in years:
            raise r.Invalid(f"No registers for {args.year}. Published years: {', '.join(years)}.")
        rows = [x for x in rows if x["month"].startswith(str(args.year))]
    return r.finish(meta, rows, [], NOTE + " One register per minister per month. Registers before these are PDFs linked from " + URL
                    + "/lists-of-advice-provided-to-ministers-2019-2025")


def advice(args, meta):
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", args.month):
        raise r.Invalid("--month must look like 2026-04.")
    words = r.plain(" ".join(args.words)).split()
    if args.words and not words:
        raise r.Invalid("Give a word to look for.")
    everything = pick(registers(meta), args.minister)
    chosen = [x for x in everything if x["month"] == args.month]
    if not chosen:
        raise r.Invalid(f"No register is published for {args.month}. The newest is {everything[0]['month']}, the oldest {everything[-1]['month']}.")
    rows, skipped, read_pages, failure, stamps = [], [], [], None, []
    for item in chosen:
        try:
            _, node, documents, when = read(item["url"])
        except (r.nzfetch.FetchError, ValueError) as exc:
            failure = exc
            skipped.append(f"{item['minister']}: {exc}")
            continue
        got, bad, tables = advice_rows(node, item, documents)
        stamps.append(day(when.get("last_updated", "")) or day(when.get("publication_date", "")) or "")
        used = {u for x in got for u in x["documents"]}
        lists = [d["url"] for d in documents if is_list(d)]
        read_pages.append({**item, "published": day(when.get("publication_date", "")), "updated": day(when.get("last_updated", "")),
                           "full_list_on_page": tables > 0, "listed": len(got) if tables else None, "list_documents": lists,
                           "other_documents": [d["url"] for d in documents if d["url"] not in used and d["url"] not in lists]})
        rows += got
        skipped += bad
    if failure and not read_pages:
        raise failure
    meta["registers"] = read_pages
    meta["latest_data"] = args.month
    meta["page_updated"] = max(stamps)
    found = [x for x in rows if has(words, f"{x['title']} {x['reference'] or ''}")]
    absent = without_register(everything, args.month)
    meta["no_register"] = absent
    meta["full_list"] = not skipped and not absent and all(x["full_list_on_page"] for x in read_pages)
    short = [x["minister"] for x in read_pages if not x["full_list_on_page"]]
    note = (NOTE + " Titles the Ministry withheld are kept as withheld records, so a word search cannot find them. "
            "A record with no document was listed but not released on the page.")
    if short:
        note += (f" NOT A FULL LIST for {'; '.join(short)}: that page has no table, so only the documents released on it are shown. "
                 "The complete list is in the PDF marked is_list_of_all_advice, where there is one.")
    if absent:
        note += (f" NO REGISTER for {args.month} has been published for {'; '.join(absent)}, so nothing here shows what they were sent.")
    return r.finish(meta, found, skipped, note, listed=len(rows))


def without_register(everything, month):
    """Ministers with registers before this month, and after it or in the year before it, but none for the month itself."""
    out = []
    recent_enough = f"{int(month[:4]) - 1}{month[4:]}"
    for name in sorted({x["minister"] for x in everything}):
        months = {x["month"] for x in everything if x["minister"] == name}
        if month not in months and min(months) < month and max(months) >= recent_enough:
            out.append(name)
    return out


def reference(text):
    match = re.match(r"(H?20\d{6,})\b", text)
    return match[1] if match else None


def is_list(document):
    """The Ministry's own list of the month's briefings, rather than one of the briefings."""
    name = r.plain(document["name"])
    return not reference(document["name"]) and "briefings" in name and ("list" in name or "memos" in name)


def advice_rows(node, item, documents):
    """Rows of the page's table, each with its released document, or just the documents when there is no table."""
    out, bad, tables = [], [], 0
    for table in node.all("table"):
        lines = r.grid(table)
        if not lines or [r.plain(c) for c in lines[0]] != ["date sent", "reference", "title"]:
            continue
        tables += 1
        for cells in lines[1:]:
            when = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(20\d\d)", cells[0]) if len(cells) == 3 else None
            try:
                sent = r.date(int(when[3]), int(when[2]), int(when[1])).isoformat()
            except (TypeError, ValueError):
                sent = None
            if not sent or not cells[2]:
                bad.append(f"{item['minister']}: {' | '.join(cells)}")
                continue
            links = [d["url"] for d in documents if cells[1] and reference(d["name"]) == cells[1]]
            out.append({"minister": item["minister"], "date_sent": sent, "reference": cells[1] or None, "title": cells[2],
                        "withheld": r.plain(cells[2]).startswith("withheld"), "documents": links, "url": item["url"]})
    if tables:
        return out, bad, tables
    for document in documents:
        out.append({"minister": item["minister"], "date_sent": None, "reference": reference(document["name"]),
                    "title": document["name"], "withheld": False, "documents": [document["url"]], "url": item["url"],
                    "is_list_of_all_advice": is_list(document)})
    return out, bad, 0


def parser():
    top = r.Parser(description=__doc__)
    commands = top.add_subparsers(dest="command", required=True)

    def add(name, text, job):
        sub = commands.add_parser(name, help=text, description=text)
        sub.set_defaults(job=job)
        sub.add_argument("--json", action="store_true", help="machine-readable output")
        return sub

    sub = add("recent", "newest news, publications and information releases", recent)
    sub.add_argument("words", nargs="*", help="only items whose title, type or full description has all these words")
    sub.add_argument("--kind", help="news, publications or releases (default: all three)")
    sub = add("search", "every page whose address has all these words, back to the oldest", search)
    sub.add_argument("words", nargs="+")
    sub.add_argument("--kind", help="news, publications or releases (default: all three)")
    sub.add_argument("--limit", type=int, default=20)
    sub.add_argument("--offset", type=int, default=0)
    sub = add("show", "dates, summary and documents of one page", show)
    sub.add_argument("address", help="page address from recent or search")
    sub = add("advice", "advice sent to ministers in one month", advice)
    sub.add_argument("words", nargs="*", help="only titles or references with all these words")
    sub.add_argument("--month", required=True, help="month the advice was sent, such as 2026-04")
    sub.add_argument("--minister", help="such as health, mental-health, Costello or Seymour")
    sub = add("registers", "which months of ministerial advice are published", advice_list)
    sub.add_argument("--minister")
    sub.add_argument("--year", type=int)
    return top


def line(row):
    if "date_sent" in row:
        return f"{row['date_sent'] or 'date in PDF'} {row['reference'] or ''} {row['title']} [{row['minister']}] {' '.join(row['documents'])}"
    if "month" in row:
        return f"{row['month']} {row['minister']} {row['url']}"
    if "name_from_address" in row:
        return f"{row['kind']}: {row['name_from_address']} (page changed {row['last_modified']}) {row['url']}"
    text = f"{row['published']}{' (updated ' + row['updated'] + ')' if row['updated'] else ''} {row['kind']}: {row['title']}\n  {row['url']}"
    if row.get("oia_response_date"):
        text += f"\n  OIA response dated {row['oia_response_date']}"
    if "documents" in row:
        text += "\n  " + row["summary"] + "".join(f"\n  - {d['name']} ({d['format']}, {d['size']}) {d['url']}" for d in row["documents"])
        text += "".join(f"\n  - on another site: {d['name']} {d['url']}" for d in row["other_sites"])
    return text


def run(argv):
    return r.run(argv, parser, lambda args, meta: args.job(args, meta), url=URL, publisher=OWNER, licence=LICENCE)


def main(argv):
    return r.show(run(argv), line, "--json" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
