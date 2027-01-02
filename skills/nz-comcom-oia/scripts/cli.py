#!/usr/bin/env python3
"""Search the Commerce Commission's register of released Official Information Act responses."""
from __future__ import annotations

import html
import json
import re
import urllib.parse
from datetime import datetime
from typing import Any

import support
from support import ArgumentParser, SkillError, changed, day, fold, one_of, plain, positive, run

import empty_page  # noqa: E402  (support puts lib/ on the path)

PAGE = "https://www.comcom.govt.nz/about-us/requesting-official-information/oia-register/"
NAME = "nz-comcom-oia"
SIZE = 500
MAX_PAGES = 10
ITEM = re.compile(r'<li\b[^>]*class="[^"]*\bdownload-document-result\b[^"]*"[^>]*>(.*?)</li>', re.S)
REGISTER_NOTE = ("The register holds selected responses. Requests for personal information are not published, and responses about open "
                 "investigations generally are not. A complaint is an allegation, not a finding.")
COLUMNS = ("response_date", "reference", "title", "category", "document_url")


def spans(item: str, name: str) -> list[str]:
    return [plain(text) for text in re.findall(rf'<(?:span|div)\b[^>]*class="download-document-result__{name}"[^>]*>(.*?)</(?:span|div)>', item, re.S)]


def record(item: str) -> dict[str, Any]:
    """One response. Raises ValueError when it has no title or document."""
    link = re.search(r'\bhref="([^"]+)"', item)
    title = spans(item, "file-title")
    if not link or not title or not title[0]:
        raise ValueError("no title or link")
    url = urllib.parse.urljoin(PAGE, html.unescape(link.group(1)))
    if urllib.parse.urlparse(url).hostname not in support.HOSTS:
        raise ValueError("document on another site")
    given = dict(zip((label.rstrip(":").casefold() for label in spans(item, "file-reference")), spans(item, "file-reference-number")))
    try:
        when = datetime.strptime(given.get("response date", ""), "%d %b %Y").date().isoformat()
    except ValueError:
        when = None
    categories = spans(item, "category")
    size = " ".join(spans(item, "file-size") + spans(item, "file-extension")).strip("() ").replace(" ,", ",")
    return {"title": title[0], "response_date": when, "reference": given.get("response reference") or None,
            "category": categories[0] if categories else None, "sub_category": categories[1] if len(categories) > 1 else None,
            "file": size or None, "document_url": url}


def one_page(query: str, number: int) -> tuple[int, list[str], str]:
    """(total the site reports, result blocks, the page)"""
    url = f"{PAGE}?{urllib.parse.urlencode({'q': query, 'size': SIZE, 'sort': 'recent', 'page': number})}"
    text = support.fetch(url).decode("utf-8", "replace")
    total = re.search(r'<filter-page\b[^>]*?\s:total="(\d+)"', text, re.S)
    if not total:
        raise changed("the OIA register page no longer gives a number of results")
    try:
        empty_page.loaded(text)
    except ValueError as exc:
        raise changed(str(exc)) from exc
    return int(total.group(1)), ITEM.findall(text), text


def register(query: str) -> tuple[list[dict[str, Any]], list[str], dict[str, list[str]], int]:
    """(responses, those that could not be read, categories with their topics, total the site reports)"""
    total, items, text = one_page(query, 1)
    if total == 0:
        if items:
            raise changed("the register reports no results and lists some")
        try:
            empty_page.check(text, region="li.no-results", notice="No results found.")
        except ValueError as exc:
            raise changed(f"the register gave no results without saying so clearly: {exc}") from exc
    pages = 1
    while len(items) < total and pages < MAX_PAGES:
        pages += 1
        again, more, _ = one_page(query, pages)
        if again != total or not more:
            break
        items += more
    records, skipped, seen = [], [], set()
    for position, item in enumerate(items, 1):
        try:
            entry = record(item)
        except ValueError as exc:
            skipped.append(f"entry {position} ({exc})")
            continue
        if entry["document_url"] not in seen:
            seen.add(entry["document_url"])
            records.append(entry)
    if total and not records:
        raise changed("none of the listed responses could be read")
    found = re.search(r":data-filters='(\[.*?\])'", text, re.S)
    topics: dict[str, list[str]] = {}
    try:
        for group in json.loads(html.unescape(found.group(1))) if found else []:
            for option in group["options"]:
                if group["field"] == "category":
                    topics.setdefault(option["value"], [])
                elif option.get("parent"):
                    topics.setdefault(option["parent"], []).append(option["value"])
    except (ValueError, KeyError, TypeError) as exc:
        raise changed(f"the register's category list could not be read: {exc}") from exc
    if not topics:
        raise changed("the register no longer lists its categories")
    return records, skipped, topics, total


def number_parts(text: str) -> set[tuple[int, int]]:
    return {(int(a), int(b)) for a, b in re.findall(r"(?<![\d.])(\d{2})\.(\d{1,3})(?!\d)", text)}


def register_warnings(total: int, read: int, skipped: list[str]) -> list[str]:
    return [f"INCOMPLETE: the site reports {total} responses and {read} were read."] if read + len(skipped) < total else []


def answer(records: list[dict[str, Any]], skipped: list[str], limit: int | None, warnings: list[str], note: str) -> support.Answer:
    undated = [r["title"] for r in records if r["response_date"] is None]
    if undated:
        warnings.append(f"{len(undated)} response(s) have no readable date: {'; '.join(undated[:3])}")
    shown, counts = support.page(records, limit)
    counts["complete"] = counts["complete"] and not any(text.startswith("INCOMPLETE") for text in warnings)
    dates = [r["response_date"] for r in records if r["response_date"]]
    extra = {"source_url": PAGE, "latest_data": max(dates) if dates else None, **counts,
             "note": f"{note} {REGISTER_NOTE}".strip()}
    return shown, support.finish(extra, warnings, skipped), COLUMNS


def narrow(records: list[dict[str, Any]], topics: dict[str, list[str]], args: Any, skipped: list[str]) -> list[dict[str, Any]]:
    if args.start and args.end and args.start > args.end:
        raise SkillError(2, f"--from {args.start} is after --to {args.end}")
    if args.category:
        names = set(topics) | {topic for group in topics.values() for topic in group}
        wanted = one_of(args.category, names, "category")
        records = [r for r in records if wanted in (r["category"], r["sub_category"])]
    if args.start or args.end:
        skipped.extend(f"no readable date for {r['title']}" for r in records if not r["response_date"])
    if args.start:
        records = [r for r in records if r["response_date"] and r["response_date"] >= args.start.isoformat()]
    if args.end:
        records = [r for r in records if r["response_date"] and r["response_date"] <= args.end.isoformat()]
    return records


def cmd_search(args):
    query = " ".join(args.words).strip()
    if not fold(query):
        raise SkillError(2, "give at least one word to search for")
    records, skipped, topics, total = register("")
    if not total:
        raise changed("the register is empty")
    strict = [entry for entry in records if in_title(query, entry["title"], entry["reference"] or "")]
    chosen = [{**entry, "match": "all words in title" if in_title(query, entry["title"]) else "response reference"}
              for entry in strict]
    note = "The full register is searched by title and response reference."
    warnings = register_warnings(total, len(records), skipped)
    if args.loose:
        loose, omitted, _, loose_total = register(query)
        urls = {entry["document_url"] for entry in strict}
        chosen += [{**entry, "match": "loose"} for entry in loose if entry["document_url"] not in urls]
        skipped.extend(omitted)
        if len(loose) + len(omitted) < loose_total:
            warnings.append(f"INCOMPLETE: the site reports {loose_total} loose matches and {len(loose)} were read.")
    shown, meta, columns = answer(narrow(chosen, topics, args, skipped), skipped, args.limit, warnings, note)
    return shown, meta, ("match", *columns) if args.loose else columns


def stem(word: str) -> str:
    """Enough of a word to match its plural or past form: complaints and complained, grocery and groceries."""
    if re.fullmatch(r"\w+aints?", word):
        return word.rstrip("s")[:-1]
    return re.sub(r"(?:ies|ing|ed|es|s|y)$", "", word) if len(word) > 4 else word


def in_title(query: str, title: str, reference: str = "") -> bool:
    if number_parts(query):
        if not number_parts(query) <= (number_parts(title) | number_parts(reference)):
            return False
        query = re.sub(r"(?<![\d.])\d{2}\.\d{1,3}(?!\d)", " ", query)
    have = fold(title).split()
    return all(any(word.startswith(stem(wanted)) for word in have) for wanted in fold(query).split())


def cmd_recent(args):
    records, skipped, topics, total = register("")
    if not total:
        raise changed("the register is empty")
    warnings = register_warnings(total, len(records), skipped)
    return answer(narrow(records, topics, args, skipped), skipped, args.limit, warnings, "")


def cmd_get(args):
    wanted = number_parts(args.reference)
    if len(wanted) != 1:
        raise SkillError(2, f"expected a reference such as 26.039, got {args.reference!r}")
    records, skipped, _topics, total = register("")
    if not total:
        raise changed("the register is empty")
    warnings = register_warnings(total, len(records), skipped)
    hits = [r for r in records if wanted & number_parts(r["reference"] or "")]
    if any(not r["reference"] for r in records):
        skipped = skipped + [f"no response reference for {r['title']}" for r in records if not r["reference"]]
    shown = answer(hits, skipped, None, warnings, "" if hits else f"No response with reference {args.reference} found among the references read.")
    shown[1].setdefault("latest_data", None)
    if not hits:
        shown[1]["latest_data"] = max((r["response_date"] for r in records if r["response_date"]), default=None)
    return shown


def cmd_categories(args):
    records, skipped, topics, total = register("")
    rows = []
    for name in sorted(topics):
        rows.append({"category": name, "within": None, "responses": sum(r["category"] == name for r in records)})
        rows += [{"category": topic, "within": name, "responses": sum(r["sub_category"] == topic for r in records)} for topic in topics[name]]
    rows.append({"category": "(none given)", "within": None, "responses": sum(r["category"] is None for r in records)})
    dates = [r["response_date"] for r in records if r["response_date"]]
    warnings = register_warnings(total, len(records), skipped)
    extra = {"latest_data": max(dates, default=None), "responses_on_register": total, "total": len(rows), "returned": len(rows), "complete": not warnings, "note": REGISTER_NOTE}
    return rows, support.finish(extra, warnings, skipped), ("category", "within", "responses")


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, summary: str, filters: bool) -> Any:
        command = commands.add_parser(name, help=summary)
        command.set_defaults(func=func)
        command.add_argument("--json", action="store_true", help="machine-readable output")
        if filters:
            command.add_argument("--category", help="category or topic, such as Grocery; see the categories command")
            command.add_argument("--from", dest="start", type=day, help="earliest response date, YYYY-MM-DD")
            command.add_argument("--to", dest="end", type=day, help="latest response date, YYYY-MM-DD")
            command.add_argument("--limit", type=positive, default=20, help="most responses to return (default 20)")
        return command

    search = add("search", cmd_search, "find responses by words in the title", True)
    search.add_argument("words", nargs="+", help="words to look for; a title must have all of them")
    search.add_argument("--loose", action="store_true", help="add the site's other matches, which can be unrelated")
    add("recent", cmd_recent, "newest responses first", True)
    add("get", cmd_get, "one response by its reference", False).add_argument("reference", help="such as 26.039")
    add("categories", cmd_categories, "categories and topics, with how many responses each has", False)
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(NAME, build(), argv, PAGE)


if __name__ == "__main__":
    raise SystemExit(main())
