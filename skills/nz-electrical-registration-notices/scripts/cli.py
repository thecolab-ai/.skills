#!/usr/bin/env python3
"""EWRB registration classes, their limits of work and entry standards, and the Board's registration announcements."""
from __future__ import annotations

import re
import sys
from datetime import date
from urllib.parse import urljoin, urlsplit

import ewrb
from ewrb import Invalid, day, plain, prose, words
from provenance import result_envelope

INDEX = ewrb.ROOT + "/about-us/our-board/rules-of-the-board/secondary-legislation/"
CHANGES = ewrb.ROOT + "/registration/changes-to-electrical-worker-registration/registration-class-changes/"
NEWS = ewrb.ROOT + "/about-us/news-and-notices/"
CATEGORIES = {"legislation": ("78", "Legislation, standards and policy"), "registration": ("79", "Registration and licensing")}
CLASSES_TITLE = "electricity prescribed classes of registration for electrical workers notice"
NOTE = ("The Board's published text, not legal advice and not a ruling on whether a person may do a job. "
        "The Gazette notice is the official version.")
MAX_PAGES = 30


def cells(row) -> list:
    return [cell for cell in row.children if not isinstance(cell, str) and cell.tag in ("td", "th")]


def links(page, node) -> list[dict]:
    return [{"text": words(page, a).replace("(external link)", "").strip(), "url": urljoin(INDEX, a.get("href"))}
            for a in node.walk() if a.tag == "a" and a.get("href") and not a.get("href").startswith("#")]


def content(page, heading=None):
    """Top-level children of every content block on a page, in reading order."""
    body = ewrb.article(page, heading)
    blocks = [node for node in body.walk() if "contentblock" in node.classes()]
    return [child for block in blocks for child in block.children if not isinstance(child, str)]


# -- the notices -------------------------------------------------------------------------

def notices() -> tuple[list[dict], str]:
    """Every notice in the Board's index, newest first, and where the newest registration classes notice is."""
    page = ewrb.fetch(INDEX)
    body = ewrb.article(page, "Secondary Legislation")
    found = []
    for node in body.walk():
        if node.tag == "a" and "linklist-mainlink" in node.classes():
            title = words(page, node)
            year = re.search(r"\b(20\d\d)\b\s*$", title)
            if plain(title).startswith(CLASSES_TITLE) and not year:
                raise ValueError(f"Undated registration notice in the index: {title}")
            found.append({"title": title, "year": int(year[1]) if year else None, "url": urljoin(INDEX, node.get("href"))})
    kinds: dict[str, int] = {}
    for row in found:
        kind = plain(re.sub(r"\s*20\d\d\s*$", "", row["title"]))
        row["kind"] = kind
        kinds[kind] = max(kinds.get(kind, 0), row["year"] or 0)
    if not kinds.get(CLASSES_TITLE):
        raise ValueError("the index no longer lists a registration classes notice")
    newest = next(row["url"] for row in found if row["kind"] == CLASSES_TITLE and row["year"] == kinds[CLASSES_TITLE])
    for row in found:
        row["newest_of_its_title"] = row["year"] == kinds[row.pop("kind")]
    if not newest.startswith(INDEX):
        raise ValueError("the registration classes notice has moved off the Board's index")
    return sorted(found, key=lambda row: (-(row["year"] or 0), row["title"])), newest


def items(text: str) -> list[tuple[int, str | None]]:
    """The item numbers in "Items: 6 (Electrician), 18 (...) and 2-5", with any class name given."""
    out: list[tuple[int, str | None]] = []
    for low, high, name in re.findall(r"\b(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?(?:\s*\(((?:[^()]|\([^()]*\))*)\))?", text):
        out += [(n, name or None) for n in range(int(low), int(high or low) + 1)]
    return out


def notice(url: str, others: list[dict]) -> dict:
    """The clauses and the two schedules of a registration classes notice."""
    page = ewrb.fetch(url)
    found: dict = {"page": page, "issued": None, "clauses": [], "work": {}, "standards": {}, "skipped": [], "special": []}
    part, clause = "", None
    title = next(row["title"] for row in others if row["url"] == url)
    for node in content(page, title):
        text = words(page, node)
        if node.tag == "h2":
            part, clause = text, None
        elif node.tag == "h4" and plain(part) == "notice":
            number, _, title = text.partition(".")
            clause = {"clause": int(number) if number.strip().isdigit() else None, "title": (title or text).strip(), "text": "", "links": []}
            found["clauses"].append(clause)
        elif node.tag == "table" and re.match(r"schedule [12]\b", plain(part)):
            schedule(page, node, part, found)
        elif clause is not None:
            if node.tag == "table":
                rows = [cells(row) for row in node.walk() if row.tag == "tr"]
                piece = "\n".join(" | ".join(words(page, cell) for cell in row) for row in rows)
                if plain(clause["title"]) == "commencement":
                    if any(len(row) != 2 for row in rows):
                        raise ValueError("Unreadable commencement table")
                    found["special"] += [(words(page, row[0]), words(page, row[1])) for row in rows if len(row) == 2 and row[0].tag == "td"]
            else:
                piece = prose(page, node)
            clause["text"] = "\n".join(filter(None, (clause["text"], piece)))
            clause["links"] += links(page, node)
        elif issued := re.search(r"Issued at \w+ this (\d+)(?:st|nd|rd|th)? day of (\w+ \d{4})", text):
            found["issued"] = day(f"{issued[1]} {issued[2]}")
    if not found["work"] or not found["standards"] or not found["clauses"]:
        raise ValueError("the notice no longer has clauses and two schedules")
    return found


def schedule(page, table, part: str, found: dict) -> None:
    first = plain(part).startswith("schedule 1")
    rows = [cells(row) for row in table.walk() if row.tag == "tr"]
    heads = [plain(words(page, cell)) for cell in rows[0]]
    if heads != ["item", "class of registration", "prescribed electrical work" if first else "minimum standards for registration"]:
        raise ValueError(f"{part} has different columns: {heads}")
    target = found["work" if first else "standards"]
    for row in rows[1:]:
        number = words(page, row[0]) if row else ""
        text = prose(page, row[2]) if len(row) == 3 else ""
        name = words(page, row[1]) if len(row) == 3 else ""
        if not number.isdigit() or int(number) in target or not name or not text:
            found["skipped"].append(f"{part.split(' ')[0]} {part.split(' ')[1]}, item {number or '?'}: {name or 'unreadable'}")
            continue
        target[int(number)] = (name, text)


def commencement(found: dict) -> tuple[str | None, dict[int, str]]:
    """The general start date, and the start date of each item that has its own."""
    text = next((c["text"] for c in found["clauses"] if plain(c["title"]) == "commencement"), "")
    general = re.search(r"commences on (\d{1,2} \w+ \d{4})", text)
    if not general or ("except" in text.lower() and not found["special"]):
        raise ValueError("The notice does not give a readable commencement rule")
    own: dict[int, str] = {}
    for which, when in found["special"]:
        listed_items = items(which)
        if not listed_items:
            raise ValueError(f"Unreadable commencement items: {which}")
        try:
            start = day(when)
        except ValueError:
            found["skipped"].append(f"Unreadable commencement date {when!r} for {which}")
            start = ""
        for number, name in listed_items:
            listed = found["work"].get(number, ("",))[0]
            # The 2023 notice first named the wrong items here. A name that disagrees means no date is safe.
            if name and plain(name) != plain(listed):
                found["skipped"].append(f"Commencement of item {number}: the notice calls it {name!r} here and {listed!r} in Schedule 1")
                own[number] = ""
                for item, (label, _) in found["work"].items():
                    if plain(label) == plain(name):
                        own[item] = ""
            elif number in own and own[number] != start:
                found["skipped"].append(f"Conflicting commencement dates for item {number}")
                own[number] = ""
            else:
                own[number] = start
    return day(general[1]) if general else None, own


def classes(found: dict) -> list[dict]:
    general, own = commencement(found)
    today = ewrb.nztime.now().date().isoformat()
    rows = []
    for number in sorted(set(found["work"]) | set(found["standards"])):
        name, work = found["work"].get(number, (None, None))
        other, standards = found["standards"].get(number, (None, None))
        if name and other and plain(name) != plain(other):
            found["skipped"].append(f"Item {number}: Schedule 1 says {name!r}, Schedule 2 says {other!r}")
            continue
        if not work or not standards:
            found["skipped"].append(f"Item {number}: missing Schedule {1 if not work else 2} entry for {name or other}")
        start = own.get(number, general) or None
        rows.append({"item": number, "class": name or other, "commences": start,
                     "commenced": start <= today if start else None,
                     "prescribed_electrical_work": work, "minimum_standards": standards})
    return rows


def sections() -> list[dict]:
    """The Board's plain summary of what changed, one entry for each class."""
    page = ewrb.fetch(CHANGES)
    out: list[dict] = []
    body = ewrb.article(page, "Registration class changes")
    for block in body.walk():
        anchor = block.get("id")
        if "element" not in block.classes():
            continue
        head = next((node for node in block.walk() if node.tag == "h2"), None)
        texts = [prose(page, child) for inner in block.walk() if "contentblock" in inner.classes()
                 for child in inner.children if not isinstance(child, str) and child is not head]
        if head and any(texts):
            out.append({"heading": words(page, head), "text": "\n".join(filter(None, texts)),
                        "url": CHANGES + (f"#{anchor}" if anchor else "")})
    if not any(plain(row["heading"]) == "electrician" for row in out):
        raise ValueError("the class changes page no longer has a section for each class")
    return out


def matches(name: str, terms: list[str]) -> bool:
    have = plain(name).split()
    return all(any(word.startswith(term) for word in have) for term in terms)


def pick(names: list[str], asked: str) -> list[int]:
    """Positions of the class called *asked*, or of every class holding all its words."""
    exact = [i for i, name in enumerate(names) if plain(name) == plain(asked)]
    return exact or [i for i, name in enumerate(names) if matches(name, plain(asked).split())]


def notice_meta(url: str, found: dict, others: list[dict]) -> dict:
    latest = ewrb.changed(found["page"])
    meta = ewrb.meta(url, latest_data=latest)
    if latest:
        meta["latest_data_meaning"] = "when the Board last modified the notice page"
    meta.update(note=NOTE, notice=words(found["page"], next(n for n in found["page"].root.walk() if n.tag == "h1")),
                issued=found["issued"], site_announcement=ewrb.announcement(found["page"]),
                all_notices=others, partial=bool(found["skipped"]), skipped_count=len(found["skipped"]), skipped=found["skipped"])
    return meta


def do_classes(args) -> dict:
    others, url = notices()
    found = notice(url, others)
    rows = classes(found)
    total = len(rows)
    if args.search:
        rows = [row for row in rows if matches(row["class"], plain(args.search).split())]
    meta = notice_meta(url, found, others)
    meta.update(total=total, returned=len(rows))
    return result_envelope([{k: row[k] for k in ("item", "class", "commences", "commenced")} for row in rows], meta)


def do_class(args) -> dict:
    asked = args.name.strip()
    others, url = notices()
    found = notice(url, others)
    rows = classes(found)
    try:
        summary, trouble, cause = sections(), None, None
    except (ewrb.nzfetch.FetchError, ValueError) as exc:
        cause = exc
        summary, trouble = [], f"The Board's summary of class changes could not be read, so transition rules may be missing: {exc}"
    # Classes the notice dropped are still described on the changes page, and one of them can be the very name asked for.
    dropped = [s for s in summary if "class has been revoked" in s["text"]]
    names = [re.sub(r"\s+[-–—]\s+\w+\s*$", "", s["heading"]) for s in dropped]
    chosen = [row for row in rows if asked == str(row["item"])] if asked.isdigit() else [rows[i] for i in pick([r["class"] for r in rows], asked)]
    if plain(asked) in map(plain, names) and plain(asked) not in (plain(row["class"]) for row in rows):
        chosen = []
    out = []
    for row in chosen:
        base = plain(re.sub(r"\(.*", "", row["class"]))
        out.append({**row, "in_current_notice": True,
                    "board_summary": [s for s in summary if plain(s["heading"]) in (plain(row["class"]), base)
                                      or "(" in row["class"] and plain(s["heading"]) == "endorsed registration classes"]})
        if not trouble and not out[-1]["board_summary"]:
            found["skipped"].append(f"No Board summary for {row['class']}. Transition rules may be missing")
    if not out and not asked.isdigit():
        for i in pick(names, asked) or pick([s["heading"] for s in dropped], asked):
            out.append({"item": None, "class": dropped[i]["heading"], "commences": None, "commenced": None, "prescribed_electrical_work": None,
                        "minimum_standards": None, "in_current_notice": False, "board_summary": [dropped[i]]})
    if not out:
        lost = [text for text in found["skipped"] if matches(text, plain(asked).split())]
        if lost:
            raise ValueError("the matching entries could not be read: " + "; ".join(lost))
        if cause:  # the name may be a dropped class, which only that page describes
            raise cause
        raise Invalid(f"No registration class matches {asked!r}. Classes: " + "; ".join(f"{r['item']} {r['class']}" for r in rows))
    meta = notice_meta(url, found, others)
    if trouble:
        meta.update(partial=True, skipped_count=meta["skipped_count"] + 1, skipped=[*meta["skipped"], trouble])
    shown = {row["class"] for row in out}
    bases = {plain(re.sub(r"\(.*", "", name)) for name in shown}
    meta["returned"] = len(out)
    meta["related_classes"] = [f"{r['item']} {r['class']}" for r in rows if plain(re.sub(r"\(.*", "", r["class"])) in bases and r["class"] not in shown]
    meta["transition_rules"] = [c for c in found["clauses"] if "transition" in plain(c["title"]) or "remains" in plain(c["title"])]
    return result_envelope(out, meta)


def do_provisions(args) -> dict:
    others, url = notices()
    found = notice(url, others)
    commencement(found)
    rows = [c for c in found["clauses"] if not args.search or matches(c["title"] + " " + c["text"], plain(args.search).split())]
    meta = notice_meta(url, found, others)
    meta["returned"] = len(rows)
    return result_envelope(rows, meta)


# -- announcements -----------------------------------------------------------------------

def feed(category: str) -> tuple[list[dict], list[str], object]:
    """Every announcement in one category. Later pages repeat the earlier ones, so entries are kept by address."""
    number, label = CATEGORIES[category]
    rows: dict[str, dict] = {}
    skipped: set[str] = set()
    for turn in range(MAX_PAGES):
        url = f"{NEWS}?category={number}" + (f"&start={turn * 10}" if turn else "")
        page = ewrb.fetch(url)
        ewrb.article(page, "News and notices")
        chosen = [node for node in page.root.walk() if node.tag == "option" and "selected" in node.attrs and node.get("value") == number]
        if page.field("category") != [(number, True)] or plain(words_of(chosen)) != plain(label):
            raise ValueError(f"the news page did not select the category {label!r}")
        before = len(rows) + len(skipped)
        entries = page.find(".c-news-list-results li.linklist-item")
        for entry in entries:
            read_entry(page, entry, category, rows, skipped)
        if not entries:
            ewrb.empty_page.check(page.markup, region=".c-news-list-results", notice="No news found.")
            break
        if page.next_links():
            ewrb.empty_page.loaded(page.markup)
        else:
            ewrb.empty_page.whole_list(page.markup)
            break
        if len(rows) + len(skipped) == before:
            raise ValueError("the news pages stopped moving on before the end of the list")
    else:
        raise ValueError(f"the news list is longer than {MAX_PAGES} pages")
    return list(rows.values()), sorted(skipped), page


def words_of(nodes) -> str:
    return " ".join(child for node in nodes for child in node.children if isinstance(child, str))


def read_entry(page, entry, category: str, rows: dict, skipped: set) -> None:
    link = next((n for n in entry.walk() if n.tag == "a" and "linklist-mainlink" in n.classes()), None)
    when = next((n.get("datetime") for n in entry.walk() if n.tag == "time"), "")
    title = words(page, link) if link else ""
    url = urljoin(NEWS, link.get("href")) if link and link.get("href").strip() else ""
    try:
        published = date.fromisoformat(when.strip()[:10]).isoformat()
        if not title or not url.startswith(ewrb.ROOT + "/"):
            raise ValueError
    except ValueError:
        skipped.add(title or words(page, entry) or "unreadable entry")
        return
    text = " ".join(words(page, n) for n in entry.walk() if "linklist-desc" in n.classes())
    rows[url] = {"title": title, "published": published, "summary": text or None, "categories": [category], "url": url}


def do_news(args) -> dict:
    since = None
    if args.since:
        try:
            since = date.fromisoformat(args.since).isoformat()
        except ValueError:
            raise Invalid("--since needs a date such as 2026-08-01") from None
    if not 1 <= args.limit <= 200:
        raise Invalid("--limit must be from 1 to 200")
    asked = [args.category] if args.category else list(CATEGORIES)
    rows: dict[str, dict] = {}
    skipped: list[str] = []
    page = None
    for category in asked:
        got, lost, page = feed(category)
        skipped += [text for text in lost if text not in skipped]
        for row in got:
            if row["url"] in rows:
                rows[row["url"]]["categories"] += row["categories"]
            else:
                rows[row["url"]] = row
    ordered = sorted(rows.values(), key=lambda row: row["published"], reverse=True)
    if not ordered and skipped:
        raise ValueError("no announcement could be read")
    found = [row for row in ordered if (not since or row["published"] >= since)
             and (not args.search or matches(f"{row['title']} {row['summary']}", plain(args.search).split()))]
    url = NEWS + (f"?category={CATEGORIES[asked[0]][0]}" if len(asked) == 1 else "")
    meta = ewrb.meta(url, latest_data=ordered[0]["published"] if ordered else None)
    meta.update(latest_data_meaning="newest announcement in the categories read", note="Titles and summaries only. Use `read` for the full text.",
                categories=[CATEGORIES[c][1] for c in asked], total_read=len(ordered), matched=len(found), returned=min(len(found), args.limit),
                truncated=len(found) > args.limit, site_announcement=ewrb.announcement(page),
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
    return result_envelope(found[:args.limit], meta)


def do_read(args) -> dict:
    parts = urlsplit(urljoin(NEWS, args.announcement.strip()))
    slug = re.fullmatch(r"/about-us/news-and-notices/([a-z0-9-]+)/?", parts.path)
    if parts.netloc not in (ewrb.HOST, "ewrb.govt.nz") or not slug:
        raise Invalid("Give the address of an announcement from `news`, or the last part of it")
    url = f"{NEWS}{slug[1]}/"
    try:
        page = ewrb.fetch(url)
    except ewrb.nzfetch.UnexpectedReply as exc:
        if getattr(exc, "status", None) == 404:
            raise Invalid(f"EWRB has no announcement at {url}") from None
        raise
    body = ewrb.article(page)
    stamp = next((n for n in body.walk() if n.tag == "time" and "article-date" in n.classes()), None)
    if stamp is None:
        raise ValueError("the page is not a dated announcement")
    lines, found = [], []
    for node in body.walk():
        if "article-intro" in node.classes():
            lines.append(prose(page, node))
    for node in content(page):
        lines.append(("## " if node.tag in ("h2", "h3") else "") + prose(page, node))
        found += links(page, node)
    if not any(line.strip("# ") for line in lines):
        raise ValueError("the announcement has no readable text")
    published = date.fromisoformat(stamp.get("datetime")[:10]).isoformat()
    meta = ewrb.meta(url, latest_data=published)
    meta.update(latest_data_meaning="date published", note=NOTE, site_announcement=ewrb.announcement(page), partial=False)
    title = next((words(page, n) for n in body.walk() if n.tag == "h1"), "")
    if not title:
        raise ValueError("The announcement has no readable title")
    return result_envelope([{"title": title, "published": published, "last_modified": ewrb.changed(page),
                             "text": "\n".join(line for line in lines if line.strip("# ")), "links": found, "url": url}], meta)


# -- command line ------------------------------------------------------------------------

def work(argv: list[str]) -> dict:
    parser = ewrb.Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=ewrb.Parser)

    def command(name, action, text):
        one = sub.add_parser(name, help=text, description=text, allow_abbrev=False)
        one.add_argument("--json", action="store_true", help="machine-readable output")
        one.set_defaults(action=action)
        return one

    one = command("classes", do_classes, "list the registration classes and when each one commenced")
    one.add_argument("--search", metavar="WORDS", help="only classes whose name holds these words")
    one = command("class", do_class, "work limits, minimum standards and changes for a class")
    one.add_argument("name", help='class name, words from it such as "electrician mining", or its item number')
    one = command("provisions", do_provisions, "clauses of the notice: commencement, revocation, transition")
    one.add_argument("--search", metavar="WORDS", help="only clauses holding these words")
    one = command("news", do_news, "registration and legislation announcements, newest first")
    one.add_argument("--category", choices=CATEGORIES, help="one feed only (default: both)")
    one.add_argument("--search", metavar="WORDS", help="words that must all be in the title or summary")
    one.add_argument("--since", metavar="YYYY-MM-DD", help="published on or after this date")
    one.add_argument("--limit", type=int, default=20, help="most to return (default 20)")
    one = command("read", do_read, "the full text of one announcement")
    one.add_argument("announcement", help="its address from `news`")

    args = parser.parse_args(argv)
    for key in ("search", "name", "announcement", "since"):
        if getattr(args, key, None) is not None and not plain(getattr(args, key)):
            raise Invalid(f"{key} was given no words")
    return args.action(args)


def show(data: dict) -> None:
    meta = data["meta"]
    if meta.get("notice"):
        print(f"{meta['notice']}, issued {meta['issued'] or 'date unknown'}")
    for row in data["results"]:
        if "summary" in row:
            print(f"- {row['published']} {row['title']}\n  {row['summary'] or ''}\n  {row['url']}")
        elif "clause" in row:
            print(f"\n{row['clause'] or ''}. {row['title']}\n{row['text']}")
        elif "text" in row:
            print(f"{row['title']} ({row['published']})\n\n{row['text']}")
        elif "board_summary" not in row:
            print(f"{row['item']:>3}  {row['class']} (commences {row['commences'] or 'unknown'})")
        else:
            print(f"\n=== {row['item'] or 'Not in the current notice'}: {row['class']}")
            if row["in_current_notice"]:
                print(f"Commences: {row['commences'] or 'unknown'}\nPrescribed electrical work:\n{row['prescribed_electrical_work'] or 'not readable'}")
                print(f"Minimum standards for registration:\n{row['minimum_standards'] or 'not readable'}")
            for part in row["board_summary"]:
                print(f"Board summary of changes, {part['heading']}:\n{part['text']}")
    if not data["results"]:
        print("Nothing matches." + (f" {meta['total_read']} announcements were read." if "total_read" in meta else ""))
    if meta.get("truncated"):
        print(f"Showing {meta['returned']} of {meta['matched']}. Raise --limit for more.")
    if meta.get("related_classes"):
        print("Related classes: " + "; ".join(meta["related_classes"]))
    if meta["partial"]:
        print("PARTIAL, not read: " + "; ".join(meta["skipped"]))
    print(meta["note"])


def run(argv: list[str]) -> dict:
    return ewrb.guard(NEWS if argv[:1] in (["news"], ["read"]) else INDEX, work, argv)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    return ewrb.emit(run(argv), argv, show)


if __name__ == "__main__":
    raise SystemExit(main())
