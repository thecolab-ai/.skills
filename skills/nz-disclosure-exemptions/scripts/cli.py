#!/usr/bin/env python3
"""Commerce Commission exemptions from information disclosure, for lines companies, airports and fibre."""
from __future__ import annotations

import re
from html import unescape
from typing import Any, Iterable
from urllib.parse import urljoin

from frame import Answer, Fail, Parser, get, has_words, plain, run

from letters import dates_in, read_letter
from pdf_text import PdfError

BASE = "https://www.comcom.govt.nz/regulated-industries/"
SECTORS = {
    "electricity": BASE + "electricity-lines/information-disclosure-requirements-for-electricity-distributors/exemptions-to-information-disclosure-requirements/",
    "airports": BASE + "airports/information-disclosure-requirements-for-airports/exemptions-to-airports-information-disclosure-requirements/",
    "fibre": BASE + "fibre/information-disclosure-requirements-for-fibre/exemptions-to-information-disclosure-requirements/",
}
HOSTS = ("www.comcom.govt.nz",)
SOURCE = (SECTORS["electricity"], "Commerce Commission", "CC BY 4.0")
ANCHOR = re.compile(r'<a\s[^>]*?href="([^"]*/assets/[^"]+)"[^>]*>(.*?)</a>', re.S | re.I)
TITLE = re.compile(r'class="file__title"[^>]*>(.*?)</span>', re.S | re.I)
SHARED = re.compile(r"\ball EDBs\b|\bID[- ](only )?regulated providers\b|\bID[- ]only (regulated )?providers\b", re.I)
LATER = "An exemption can be amended, extended or replaced later. Check the newer documents for the same company before treating one as current."


def text_of(html: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())


def read_index(html: str, sector: str) -> tuple[list[dict], int]:
    """Every document linked on one sector page, and how many links had no title."""
    main = re.search(r"<main\b.*?</main>", html, re.S | re.I)
    found, untitled = {}, 0
    for href, inner in ANCHOR.findall(main[0] if main else html):
        title = TITLE.search(inner)
        name = re.sub(r"\.pdf$", "", text_of(title[1]), flags=re.I) if title else ""
        if not name:
            untitled += 1
            continue
        url = urljoin(SECTORS[sector], unescape(href))
        dates = dates_in(name)
        found[url] = {"sector": sector, "title": name, "date_in_title": dates[-1] if dates else None,
                      "applies_to": "several companies" if SHARED.search(name) else "named in title", "url": url}
    if not found:
        raise Fail(6, f"the {sector} exemptions page lists no documents: its layout has changed")
    return list(found.values()), untitled


def load(sectors: Iterable[str]) -> tuple[list[dict], dict[str, Any], Fail | None]:
    documents, problems, skipped, last, stamp, failure = [], [], 0, None, None, None
    for sector in sectors:
        try:
            reply = get(SECTORS[sector], HOSTS)
            listed, untitled = read_index(reply.text, sector)
        except Fail as exc:
            failure = exc
            problems.append(f"{sector} page missing: {exc}")
            continue
        documents += listed
        last, stamp = reply.url, reply.retrieved_at
        if untitled:
            skipped += untitled
            problems.append(f"{sector} page: {untitled} document links without a title left out")
    if not documents:
        raise failure or Fail(6, "no exemption documents found")
    documents.sort(key=lambda d: d["date_in_title"] or "", reverse=True)
    dated = [d["date_in_title"] for d in documents if d["date_in_title"]]
    meta = {"source_url": last, "retrieved_at": stamp, "latest_data": dated[0] if dated else None, "partial": bool(problems),
            "skipped": skipped, "skipped_reasons": problems, "sector_pages": [SECTORS[s] for s in sectors]}
    return documents, meta, failure


def chosen(args: Any) -> list[str]:
    return list(SECTORS) if args.sector == "all" else [args.sector]


def listing(args: Any) -> Answer:
    documents, meta, _ = load(chosen(args))
    notes = [LATER]
    if args.company:
        meta["company_named"] = any(has_words(args.company, d["title"]) for d in documents)
        named = [d for d in documents if has_words(args.company, d["title"])]
        where = {d["sector"] for d in named} or set(chosen(args))
        shared = [d for d in documents if d["applies_to"] == "several companies" and d["sector"] in where and d not in named]
        if not named:
            notes.insert(0, f"No title on the pages read names '{args.company}'. That may be a different spelling, a company with no published exemption, or one these pages do not cover.")
        if shared:
            notes.insert(1, "Documents marked 'several companies' do not name this company. Read the document to see who it covers.")
        documents = sorted(named + shared, key=lambda d: d["date_in_title"] or "", reverse=True)
    if args.year:
        known = sorted({d["date_in_title"][:4] for d in documents if d["date_in_title"]})
        documents = [d for d in documents if (d["date_in_title"] or "")[:4] == str(args.year)]
        notes.append(f"--year is the year of the Commission's document, not the disclosure year. Years with documents here: {', '.join(known) or 'none'}.")
    if args.about:
        documents = [d for d in documents if has_words(args.about, d["title"])]
        notes.append("--about searches titles only, not the text of the letters.")
    if len(documents) > args.limit:
        notes.append(f"Showing the newest {args.limit} of {len(documents)}. Raise --limit for the rest.")
    meta.update(matched=len(documents), notes=notes)
    return Answer(documents[:args.limit], meta)


def pick(documents: list[dict], wanted: str, incomplete: Fail | None = None) -> dict:
    if "/" in wanted:
        match = [d for d in documents if d["url"].casefold() == wanted.strip().casefold()]
        if not match:
            if incomplete:
                raise incomplete
            raise Fail(2, "that address is not on the exemption pages: copy a url from the list command")
        return match[0]
    match = [d for d in documents if has_words(wanted, d["title"])]
    exact = [d for d in match if plain(d["title"]) == plain(wanted)]
    if len(exact or match) == 1:
        return (exact or match)[0]
    if not match:
        if incomplete:
            raise incomplete
        raise Fail(2, f"no document title has all of these words: '{wanted}'. Use the list command to see the titles")
    titles = "; ".join(d["title"] for d in match[:8])
    raise Fail(2, f"{len(match)} documents match '{wanted}'. Add a word or a date, or give the url: {titles}{'; ...' if len(match) > 8 else ''}")


def decision(args: Any) -> Answer:
    documents, index, failure = load(chosen(args))
    if index["partial"] and failure is None:
        failure = Fail(6, "; ".join(index["skipped_reasons"]))
    document = dict(pick(documents, args.document, failure))
    meta: dict[str, Any] = {"source_url": document["url"], "latest_data": document["date_in_title"],
                            "partial": index["partial"], "skipped": index["skipped"],
                            "skipped_reasons": index["skipped_reasons"], "found_on": SECTORS[document["sector"]]}
    empty = {"letter_date": None, "heading": None, "pages": None, "passages": [], "footnotes": []}
    if re.search(r"\bpresentations?\b", document["title"], re.I):
        meta.update(partial=True, skipped_reasons=meta["skipped_reasons"] + ["this file includes other organisations' presentations, so its text is not repeated here: open the url"],
                    retrieved_at=index["retrieved_at"], notes=[LATER])
        return Answer([{**document, "text_available": False, **empty}], meta)
    reply = get(document["url"], HOSTS, timeout=40)
    meta["retrieved_at"] = reply.retrieved_at
    if not reply.body.lstrip()[:5] == b"%PDF-":
        raise Fail(6, f"the source did not send a PDF: {document['url']}")
    try:
        letter = read_letter(reply.body)
    except PdfError as exc:
        letter = {**empty, "unreadable_pages": [{"page": "all", "reason": str(exc)}]}
    lost = letter.pop("unreadable_pages")
    readable = bool(letter["passages"])
    if lost or not readable:
        reasons = [f"page {p['page']}: {p['reason']}" for p in lost] or ["no paragraphs were recognised"]
        if not readable:
            reasons.insert(0, "the text of this document cannot be read here: open the url")
        meta.update(partial=True, skipped=meta["skipped"] + len(lost), skipped_reasons=meta["skipped_reasons"] + reasons)
    notes = [LATER, "dates lists every full date in a paragraph. It does not say which is a deadline: read the wording.",
             "Address blocks, signatures and contact paragraphs are left out."]
    if letter["letter_date"] and document["date_in_title"] and letter["letter_date"] != document["date_in_title"]:
        notes.insert(0, f"The letter is dated {letter['letter_date']} but its title on the website says {document['date_in_title']}.")
    if args.find and readable:
        total = len(letter["passages"])
        letter["passages"] = [p for p in letter["passages"] if has_words(args.find, p["text"], p["section"])]
        letter["footnotes"] = []
        notes.insert(0, f"{len(letter['passages'])} of {total} paragraphs have all the words '{args.find}'. Conditions may sit in the others.")
    meta["notes"] = notes
    return Answer([{**document, "text_available": readable, **letter}], meta)


def show(answer: Answer) -> Iterable[str]:
    if not answer.results:
        yield "No documents match."
    if answer.meta.get("company_named") is False:
        yield f"{answer.meta['notes'][0]}\n"
    for row in answer.results:
        yield f"{row['date_in_title'] or 'undated'}  {row['sector']}: {row['title']}" + (" [several companies]" if row["applies_to"] == "several companies" else "")
        yield f"  {row['url']}"
        if "passages" not in row:
            continue
        if row["heading"]:
            yield f"\n{row['heading']}"
        section = None
        for passage in row["passages"]:
            if passage["section"] != section:
                section = passage["section"]
                yield f"\n## {section}"
            yield f"{passage['paragraph'] + '. ' if passage['paragraph'] else ''}{passage['text']}"
        for note in row["footnotes"]:
            yield f"[footnote {note['marker'] or '?'}, page {note['page']}] {note['text']}"


def positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise ValueError
    return number


def build_parser() -> Parser:
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    find = commands.add_parser("list", help="list exemption documents, newest first")
    find.add_argument("--company", help="words from the company name, for example 'Wellington Electricity'")
    find.add_argument("--about", help="words in the title, for example 'asset management plan'")
    find.add_argument("--year", type=positive, help="year of the Commission's document")
    find.add_argument("--limit", type=positive, default=100, help="most documents to show (default 100)")
    one = commands.add_parser("decision", help="read one document, paragraph by paragraph")
    one.add_argument("document", help="its url, or enough words of its title to pick one")
    one.add_argument("--find", help="show only paragraphs that have all these words")
    for command, handler in ((find, listing), (one, decision)):
        command.add_argument("--sector", choices=[*SECTORS, "all"], default="all")
        command.add_argument("--json", action="store_true", help="machine-readable output")
        command.set_defaults(handler=handler)
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(build_parser(), lambda args: args.handler(args), show, SOURCE, argv)


if __name__ == "__main__":
    raise SystemExit(main())
