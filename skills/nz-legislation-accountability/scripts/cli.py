#!/usr/bin/env python3
"""Find consistency accountability statements and related documents from Internal Affairs, Health and the Treasury."""
from __future__ import annotations

import re
from urllib.parse import urlsplit

import common
from common import InputError, Parser, SourceError, Unsupported, inner, links, matches, plain, words
from common import nzfetch

DIA = ("https://www.dia.govt.nz/Resource-material-Regulatory-Impact-Statements-"
       "Consistency-Accountability-Statements-and-related-documents")
HEALTH = "https://www.health.govt.nz/regulation-legislation/our-legislation/regulatory-documents"
TREASURY = "https://www.treasury.govt.nz/publications/legislation/consistency-accountability-statements"
HOSTS = ("www.dia.govt.nz", "www.health.govt.nz", "www.treasury.govt.nz")
AGENCIES = {"dia": "Department of Internal Affairs", "health": "Ministry of Health", "treasury": "The Treasury"}
PUBLISHER = "Department of Internal Affairs, Ministry of Health and the Treasury"
LICENCE = "CC BY 4.0 unless otherwise stated"
SOURCE = common.Source(DIA, HOSTS)
TYPES = {"statement": "Consistency accountability statement", "analysis": "Summary of underpinning analysis",
         "reasons": "Statement of reasons"}


def document_type(text: str) -> str | None:
    text = plain(text)
    if re.search(r"\bconsistency (of )?accountability statement", text):
        return "statement"
    if re.search(r"\bsummary of (the )?underpinning analysis", text):
        return "analysis"
    return "reasons" if re.search(r"\bstatement of reasons?\b", text) else None


def record(agency: str, instrument: str, kind: str, title: str, url: str, date: str | None, written: str | None,
           summary: str | None = None) -> dict:
    return {"agency": AGENCIES[agency], "instrument": instrument, "document_type": TYPES[kind], "title": title,
            "date": date, "date_published_as": written, "summary": summary, "url": url,
            "format": "PDF" if urlsplit(url).path.casefold().endswith(".pdf") else "web page"}


def dia_documents(page) -> tuple[list[dict], list[dict], dict]:
    """Subject headings with document links. The index at the top gives each subject's month."""
    index = {}
    for anchor in page.find("a"):
        name, label = anchor.get("href"), words(anchor)
        line = next((node for node in anchor.up() if node.tag == "p"), None)
        if name.startswith("#") and label and line:
            when = re.search(re.escape(label) + r"\s*\(([A-Za-z]+) (\d{4})\)", words(line))
            month = common.month_number(when[1]) if when else None
            index[name[1:]] = {"title": label, "date": f"{when[2]}-{month:02d}" if month else None,
                               "written": f"{when[1]} {when[2]}" if when else None}
    if not index:
        raise SourceError("the index of subjects was not found")
    records, skipped, seen, group, used = [], [], set(), None, False
    for node in page.root.walk():
        if node.tag == "a" and node.get("name") in index:
            seen.add(node.get("name"))
            group, used = index[node.get("name")], False
        elif node.tag == "h2" and words(node) and used:  # a subject missing from the index
            group, used = {"title": words(node), "date": None, "written": None}, False
        elif node.tag == "li" and group:
            for link in links(node, DIA):
                kind = document_type(link["label"])
                if not kind and "/files/" not in link["url"].casefold():
                    continue  # the site's own menu
                used = True
                title = re.sub(r"\s*\((?:PDF|DOCX?)[^)]*\)$", "", link["label"], flags=re.I)
                if kind:
                    records.append(record("dia", group["title"], kind, title, link["url"], group["date"], group["written"]))
                else:
                    skipped.append({"agency": AGENCIES["dia"], "document": title, "url": link["url"], "reason": "unknown document type"})
    skipped += [{"agency": AGENCIES["dia"], "document": index[name]["title"], "reason": "in the index but not found on the page"}
                for name in index if name not in seen]
    if not records:
        raise SourceError("no documents were found under the subject headings")
    return records, skipped, {"listed": len(records) + len(skipped),
                              "note": "Every document on DIA's page. Dates are months only, and all documents are PDFs"}


def health_documents(page) -> tuple[list[dict], list[dict], dict]:
    counter = re.search(r"Displaying\s+(\d+)\s*-\s*(\d+)\s+of\s+(\d+)\s+results", words(page.root))
    items = [node for node in page.find("article") if node.inside("li")]
    if counter and counter.groups() == ("0", "0", "0") and not items and any(
            plain(words(h)) == "regulatory documents" for h in page.find("h1")):
        return [], [], {"listed": 0, "published_total": 0, "oldest_listed": None,
                        "other_document_types": 0, "note": "Health lists zero regulatory documents"}
    if not counter or not items or not 1 == int(counter[1]) <= int(counter[2]) <= int(counter[3]):
        raise SourceError("the list of regulatory documents was not found")
    records, skipped, days, others = [], [], [], 0
    for item in items:
        heading = next(iter(inner(item, "h2")), None)
        found = links(heading, HEALTH) if heading else []
        label = next((words(node) for node in inner(item, "li") if "field--name-field-types" in node.classes()), "")
        stamp = next(iter(inner(item, "time")), None)
        day = common.written_day(words(stamp)) if stamp else None
        if not found or not label or not day:
            skipped.append({"agency": AGENCIES["health"], "document": words(heading) or words(item)[:100],
                            "reason": "no title link, type or date"})
            continue
        days.append(day.isoformat())
        kind = document_type(label)
        if not kind:
            others += 1  # regulatory impact statements and the like
            continue
        summary = next((words(node) for node in inner(item, "div") if "field--name-body" in node.classes()), None)
        records.append(record("health", found[0]["label"], kind, f"{TYPES[kind]}: {found[0]['label']}", found[0]["url"],
                              days[-1], words(stamp), summary))
    expected = int(counter[2]) - int(counter[1]) + 1
    if len(items) != expected:
        skipped.append({"agency": AGENCIES["health"], "reason": f"the page says it shows {expected} documents but {len(items)} were read"})
    return records, skipped, {"listed": len(items), "published_total": int(counter[3]), "oldest_listed": min(days, default=None),
                              "other_document_types": others,
                              "note": f"Only the {len(items)} newest of Health's {counter[3]} regulatory documents can be read. "
                                      "Older ones may include more"}


def treasury_documents(page) -> tuple[list[dict], list[dict], dict]:
    headings = [node for node in page.find("h3") if "slat__title" in node.classes()]
    if not headings or not any(plain(words(node)).startswith("recent consistency accountability") for node in page.find("h2")):
        raise SourceError("the list of recent statements was not found")
    records, skipped = [], []
    for heading in headings:
        found = links(heading, TREASURY)
        slat = heading.parent
        label = next((words(node) for node in inner(slat, "div") if "resource__type" in node.classes()), "")
        stamp = next(iter(inner(slat, "time")), None)
        day = common.written_day(words(stamp)) if stamp else None
        kind = document_type(label)
        if not found or not kind or not day:
            skipped.append({"agency": AGENCIES["treasury"], "document": words(heading), "reason": "no title link, known type or date"})
            continue
        title = found[0]["label"]
        records.append(record("treasury", title.split(": ", 1)[-1], kind, title, found[0]["url"], day.isoformat(), words(stamp)))
    if not records:
        raise SourceError("no readable statements on the Treasury list")
    return records, skipped, {"listed": len(headings), "note": "Only the Treasury's list of recent statements. Its full list is in a "
                                                               "search that automated readers are asked not to use"}


LISTS = {"dia": (DIA, dia_documents), "health": (HEALTH, health_documents), "treasury": (TREASURY, treasury_documents)}


def listing(args) -> tuple[list[dict], dict]:
    query = " ".join(getattr(args, "words", []))
    if args.command == "search":
        if not plain(query):
            raise InputError("Give at least one word to search for")
        if re.search(r"(?i)\breg\W?\d", query):
            raise InputError("The lists do not show REG numbers. Search by the law's name, then use 'read' on a Health or Treasury page to see its number")
    if args.since and args.until and args.since > args.until:
        raise InputError("--from is after --to")
    asked = [args.agency] if args.agency else list(LISTS)
    records, skipped, coverage, urls, failure = [], [], [], [], None
    for agency in asked:
        url, reader = LISTS[agency]
        try:
            found, missed, about = reader(SOURCE.page(url))
        except (nzfetch.FetchError, ValueError, LookupError, AttributeError) as exc:
            if len(asked) == 1:
                raise
            failure = exc
            skipped.append({"agency": AGENCIES[agency], "reason": f"list not read: {exc}", "url": url})
            continue
        records += found
        skipped += missed
        urls.append(url)
        coverage.append({"agency": AGENCIES[agency], "url": url, "accountability_documents": len(found), **about})
    if not urls:
        raise failure
    newest = max((item["date"] for item in records if item["date"]), default=None)
    total = len(records)
    if query:
        records = [item for item in records
                   if matches(query, item["title"], item["instrument"], item["agency"], item["document_type"], item["summary"])]
    if args.type:
        records = [item for item in records if item["document_type"] == TYPES[args.type]]
    undated = 0
    if args.since or args.until:
        undated = sum(item["date"] is None for item in records)

        def within(day: str | None) -> bool:  # a month counts when any of its days could fall inside
            size = len(day or "")
            return bool(day) and (not args.since or day >= args.since.isoformat()[:size]) \
                and (not args.until or day <= args.until.isoformat()[:size])
        records = [item for item in records if within(item["date"])]
    records.sort(key=lambda item: (item["date"] or "").ljust(10, "~"), reverse=True)
    limit = args.limit or len(records)
    details = {"publisher": ", ".join(part["agency"] for part in coverage), "source_url": urls[0], "other_source_urls": urls[1:], "latest_data": newest, "records_read": total,
               "matches": len(records), "returned": min(limit, len(records)), "more_available": len(records) > limit,
               "coverage": coverage, "partial": bool(skipped), "skipped_count": len(skipped), "skipped": skipped}
    if undated:
        details["undated_matches_left_out"] = undated
    return records[:limit], details


def blocks(node) -> list[dict]:
    """Headings, paragraphs and list items of a statement in page order."""
    out = []
    for item in node.walk():
        if item.parent and item.parent.inside("table"):
            continue
        if item.tag in ("h2", "h3", "h4", "h5", "p", "li") and not (item.parent and item.parent.inside("p", "li", "figure")):
            text = words(item)
            if item.tag.startswith("h"):
                text = text.rstrip("#").strip()
            if text:
                out.append({"kind": "heading" if item.tag.startswith("h") else "text", "text": text})
        elif item.tag == "table" and not (item.parent and item.parent.inside("table")):
            for cells in common.table_rows(item):
                if cells:
                    out.append({"kind": "table row", "text": " | ".join(words(cell) for cell in cells)})
    return out


def reading(args) -> tuple[list[dict], dict]:
    address = urlsplit(args.url)
    if address.scheme != "https" or address.netloc not in HOSTS:
        raise InputError("Give the https address of a Health or Treasury document from this skill's list")
    if address.netloc == "www.dia.govt.nz":
        raise Unsupported("Internal Affairs publishes these documents only as PDFs, which its robots.txt keeps from automated readers. "
                          f"Open it in a browser: {args.url}")
    if address.netloc == "www.health.govt.nz":
        agency, good = "health", re.fullmatch(re.escape(urlsplit(HEALTH).path) + r"/[\w-]+", address.path)
    else:
        agency, good = "treasury", re.fullmatch(r"/publications/[a-z-]+/[\w-]+", address.path) and address.path != urlsplit(TREASURY).path
    if not good or address.query:
        raise InputError("That is not the address of one document. Use a url from 'list' or 'search'")
    page = SOURCE.page(args.url)
    title = words(next(iter(page.find("h1")), None))
    fields, body, label, stamps = {}, None, "", {}
    if agency == "health":
        for term in page.find("dl.feature-grid__list dt"):
            pair = common.elements(term.parent)
            fields[words(term)] = words(pair[pair.index(term) + 1])
        body = next((node for node in page.find("div") if "@container/prose" in node.classes()), None)
        label = next((words(node) for node in page.find("div") if "@container/type-group" in node.classes()), "")
        issued = next((words(node) for node in page.find("div") if "field--name-field-issue-date" in node.classes()), "")
        stamps = {"published": issued.partition(":")[2].strip()}
    else:
        for node in page.find("div"):
            if any(name.startswith("resource__field-") for name in node.classes()) and ":" in words(node):
                name, _, value = words(node).partition(":")
                fields[name.strip()] = value.strip()
        body = next((node for node in page.find("div") if "resource__body" in node.classes()), None)
        label = next((words(node) for node in page.find("div") if "resource__type" in node.classes()), "")
        stamps = {"published": fields.get("Issue date", ""), "updated": fields.get("Last updated", "")}
    parts = blocks(body) if body else []
    for part in list(parts):  # the Treasury prints some fields as the first lines of the text
        name, colon, value = part["text"].partition(": ")
        if colon and name in ("Agency responsible", "Portfolio", "Date finalised", "Identification number"):
            fields[name] = value
            parts.remove(part)
    kind = document_type(label) or document_type(title)
    published = common.written_day(stamps["published"])
    if not title or not body or not published:
        raise SourceError("the document's title, date or text was not found")
    if not kind:
        raise Unsupported(f"This page is a {label or 'different document'}, not one of: {', '.join(TYPES.values())}. Open it at {args.url}")
    files = [link for link in links(page.root, args.url) if re.search(r"\.(pdf|docx?)$", urlsplit(link["url"]).path, re.I)]
    for link in files:
        link["label"] = re.sub(r"^download ", "", link["label"])
    only_pdf = not any(part["kind"] != "heading" for part in parts) or "accessible version" in plain(parts[0]["text"])
    final = common.written_day(fields.get("Date finalised", "")) or common.written_day(fields.get("Document (signed) date", ""))
    result = {"agency": AGENCIES[agency], "title": title, "document_type": TYPES[kind],
              "regulatory_id": fields.get("Identification number"), "agency_responsible": fields.get("Agency responsible"),
              "portfolio": fields.get("Portfolio") or fields.get("Ministerial portfolio"),
              "status_on_page": fields.get("Status"), "published": published.isoformat(),
              "finalised": final.isoformat() if final else None,
              "text": [] if only_pdf else parts, "text_available": not only_pdf, "files": files, "url": args.url}
    if only_pdf:
        result["note"] = "The page has no text of the document, only the file"
    updated = common.written_day(stamps.get("updated", ""))
    return [result], {"publisher": AGENCIES[agency], "source_url": args.url, "latest_data": (updated or published).isoformat()}


def answer(args) -> tuple[list[dict], dict]:
    return reading(args) if args.command == "read" else listing(args)


def show(results: list[dict], meta: dict) -> None:
    if "coverage" not in meta:
        item = results[0]
        print(f"{item['title']}\n{item['document_type']}. {item['agency']}")
        for name in ("regulatory_id", "agency_responsible", "portfolio", "status_on_page", "published", "finalised"):
            if item[name]:
                print(f"{name.replace('_', ' ').capitalize()}: {item[name]}")
        for part in item["text"]:
            print(f"\n{part['text']}" + (":" if part["kind"] == "heading" and not part["text"].endswith((":", "?")) else ""))
        for file in item["files"]:
            print(f"\nFile: {file['label']}: {file['url']}")
        if item.get("note"):
            print(f"Note: {item['note']}")
        return
    print(f"{meta['returned']} of {meta['matches']} matches from {meta['records_read']} listed documents, newest first")
    for item in results:
        print(f"\n{item['date'] or 'no date'}  {item['document_type']}  {item['agency']}\n  {item['title']}\n  {item['url']}")
    print("\nWhat was read:")
    for part in meta["coverage"]:
        print(f"  {part['agency']}: {part['accountability_documents']} documents. {part['note']}")
    if meta.get("undated_matches_left_out"):
        print(f"{meta['undated_matches_left_out']} more match but have no date")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("search", help="find documents by words in the law's name or summary")
    search.add_argument("words", nargs="+")
    everything = sub.add_parser("list", help="list the newest documents")
    for command in (search, everything):
        command.add_argument("--agency", choices=tuple(LISTS), help="only one agency's list")
        command.add_argument("--type", choices=tuple(TYPES), help="statement, analysis or reasons")
        command.add_argument("--from", dest="since", type=common.iso_day, metavar="YYYY-MM-DD")
        command.add_argument("--to", dest="until", type=common.iso_day, metavar="YYYY-MM-DD")
        command.add_argument("--limit", type=common.count, default=50)
    read = sub.add_parser("read", help="read one Health or Treasury document page")
    read.add_argument("url", help="a url from the list")
    for command in (search, everything, read):
        command.add_argument("--json", action="store_true", help="print machine-readable JSON")
    return common.run(parser, argv, SOURCE, PUBLISHER, LICENCE, answer, show)


if __name__ == "__main__":
    raise SystemExit(main())
