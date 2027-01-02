#!/usr/bin/env python3
"""Search the documents New Zealand's Public Service Commission has published."""
from __future__ import annotations

import html
import re
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlencode, urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))

import skillbase as base  # noqa: E402
import empty_page  # noqa: E402

HOSTS = {"www.publicservice.govt.nz"}
PAGE = "https://www.publicservice.govt.nz/publications"
PUBLISHER = "Public Service Commission Te Kawa Mataaho"
LICENCE = "CC BY 4.0 unless a document says otherwise"
PER_PAGE = 25
MOST = 100
SORTS = {"latest": "date", "relevance": "relevance", "title": "title"}
NOTE = "These are the Commission's own records and the dates it lists. The documents themselves are linked, not read."


def build_parser():
    root = base.Parser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True, parser_class=base.Parser)
    command = commands.add_parser("search", help="find documents by words, type, topic and date, newest first")
    command.add_argument("words", nargs="*", help="words to look for (default every document)")
    command.add_argument("--any", action="store_true", help="match any of the words instead of all of them")
    command.add_argument("--type", help="document type, such as 'cabinet paper' or 'oia'")
    command.add_argument("--topic", help="topic, such as 'pay' or 'integrity'")
    command.add_argument("--from", dest="since", help="earliest date, YYYY-MM-DD")
    command.add_argument("--to", dest="until", help="latest date, YYYY-MM-DD")
    command.add_argument("--sort", choices=list(SORTS), default="latest", help="order (default latest)")
    command.add_argument("--limit", type=int, default=PER_PAGE, help=f"most documents to return, up to {MOST} (default {PER_PAGE})")
    command.add_argument("--offset", type=int, default=0, help="documents to skip, to see more")
    commands.add_parser("filters", help="every document type and topic the search offers")
    for command in commands.choices.values():
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return root


def fold(text: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", plain))


def words(markup: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def menu(page: str, name: str) -> dict[str, list[str]]:
    """{label: ids} of one of the form's menus. Two types appear twice, under different ids."""
    found = re.search(rf'<select name="{name}\[\]".*?</select>', page, re.S)
    options: dict[str, list[str]] = {}
    for number, label in re.findall(r'<option value="(\d+)"[^>]*>(.*?)</option>', found[0] if found else "", re.S):
        options.setdefault(words(label), []).append(number)
    if not options:
        raise base.SourceChanged(f"the publications search no longer offers its {name} menu")
    return options


def choose(query: str, names: list[str], what: str) -> str:
    wanted = fold(query)
    if not wanted:
        raise base.InputError(f"give a {what}")
    for test in (lambda n: n == wanted, lambda n: f" {wanted} " in f" {n} ", lambda n: wanted in n):
        found = [name for name in names if test(fold(name))]
        if len(found) == 1:
            return found[0]
        if found:
            raise base.InputError(f"{what} {query!r} matches more than one: {'; '.join(found)}")
    raise base.InputError(f"{what} {query!r} is not offered by the search, which has: {'; '.join(names)}")


def day(text: str, option: str) -> date:
    try:
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", text):
            raise ValueError
        return date.fromisoformat(text)
    except ValueError:
        raise base.InputError(f"{option} must be a real date as YYYY-MM-DD, not {text!r}") from None


def address(query: dict, start: int) -> str:
    return f"{PAGE}?{urlencode({**query, **({'start': start} if start else {})}, doseq=True)}"


def read(page: str, query: dict, start: int, offset: int, limit: int) -> tuple[list[dict], list[dict], int]:
    """(documents, unreadable records, total matches) on one page of results."""
    count = re.search(r"([\d,]+) - ([\d,]+) of ([\d,]+)\s*(?:results?|<)", page)
    if not count:
        raise base.SourceChanged("the results page no longer says how many documents matched")
    first, last, total = (int(n.replace(",", "")) for n in count.groups())
    types = {fold(name) for name in menu(page, "types")}
    rows, skipped = [], []
    blocks = re.split(r'<div class="result">', page)[1:]
    if total and offset >= total:
        raise base.InputError(f"--offset {offset} is past the end; {total:,} documents match")
    if (first, last) != (start + 1, min(start + PER_PAGE, total)) or len(blocks) != max(0, last - first + 1):
        raise base.SourceChanged(f"unexpected page at offset {start}: documents {first} to {last} of {total}, {len(blocks)} records")
    if not total:
        empty_page.check(page, region=".search-results__no-results", notice="Sorry, your search query did not return any results.",
                         fields={name: str(query[name]) for name in ("q", "from", "to")})
        tree = empty_page.read(page)
        for name in ("types[]", "topics[]"):
            if sorted(tree.field(name)) != sorted((value, True) for value in query.get(name, [])):
                raise base.SourceChanged("the empty page answers a different filter")
    elif last < total:
        empty_page.loaded(page)
    else:
        empty_page.whole_list(page)
    # Offsets count source positions, including any unreadable records.
    for block in blocks[max(0, offset - start):offset + limit - start]:
        link = re.search(r'<a href="([^"]+)"[^>]*class="result__title-link"([^>]*)>', block)
        heading = re.search(r'<h2 class="result__title">(.*?)</h2>', block, re.S)
        title = words(heading[1]) if heading else ""
        dated = re.search(r'class="result__date">([^<]*)<', block)
        try:
            published = datetime.strptime(dated[1].strip(), "%d %B %Y").date().isoformat()
        except (TypeError, ValueError):
            published = None
        if not title:
            skipped.append({"record": words(block)[:160], "reason": "no title"})
            continue
        if published is None and (query["from"] or query["to"]):
            skipped.append({"record": title, "reason": "no readable date for date filter"})
            continue
        size = re.search(r'data-tippy-content="([^"]*)"', link[2]) if link else None
        tags = [words(tag) for tag in re.findall(r'class="result__taxon-individual">(.*?)</span>', block, re.S)]
        about = re.search(r'<p id="\d+-metaDescription">(.*?)</p>', block, re.S)
        summary = words(about[1]) if about else ""
        rows.append({"title": title, "date": published, "types": [t for t in tags if fold(t) in types], "topics": [t for t in tags if fold(t) not in types],
                     "url": urljoin(PAGE, html.unescape(link[1])) if link else None, "file": html.unescape(size[1]) if size else "web page" if link else None,
                     **({"summary": summary} if summary and fold(summary) != fold(title) else {})})
    return rows, skipped, total


def phrase(given: list[str], any_word: bool) -> str:
    """The site matches any one word unless words are joined with AND. It splits 2026-0318 in two unless quoted."""
    text = re.sub(r"[’']s?\b", " ", " ".join(given)).strip()  # its words have no apostrophes
    if given and not fold(text):
        raise base.InputError("give words to search for")
    if '"' in text:
        return text
    return (" " if any_word else " AND ").join(f'"{w}"' if fold(w) != w.casefold() and " " in fold(w) else w for w in text.split() if fold(w))


def spellings(text: str) -> dict:
    """The site treats a word with a macron and without one as two words, so either search alone misses documents."""
    pairs = {fold(word): word for word in ("Māori", "whānau", "Kāinga", "wāhine", "Pākehā", "kōrero", "mātauranga", "hapū", "Kōkiri", "tāngata", "Manatū", "rōpū", "hāpai")}
    given = re.findall(r"\w+", text)
    other = {w: fold(w) if fold(w) != w.casefold() else pairs.get(fold(w)) for w in given}
    missed = [f"{w!r} as {o!r}" for w, o in other.items() if o and o not in {g.casefold() for g in given} and o not in given]
    return {"macrons": f"The site's search tells macrons apart. Search again with {' and '.join(missed)}, or give both spellings with --any, "
                       "before saying this is everything."} if missed else {}


def get(url: str) -> str:
    return base.get_text(url, HOSTS, gap=1.5, timeout=40)


def search(args):
    if not 1 <= args.limit <= MOST:
        raise base.InputError(f"--limit must be 1 to {MOST}")
    if args.offset < 0:
        raise base.InputError("--offset cannot be negative")
    since, until = args.since and day(args.since, "--from"), args.until and day(args.until, "--to")
    if since and until and since > until:
        raise base.InputError("--from is after --to")
    # The search ignores its filters unless the whole form is sent, blank fields included.
    query = {"q": phrase(args.words, args.any), "classification": "publication,guidance", "from": since or "", "to": until or "", "sort": SORTS[args.sort]}
    asked = {}
    if args.type or args.topic:
        form = get(address({**query, "q": ""}, 0))
        for name, value in (("types", args.type), ("topics", args.topic)):
            if value:
                options = menu(form, name)
                asked[name] = choose(value, list(options), name[:-1])
                query[f"{name}[]"] = options[asked[name]]
    first = args.offset - args.offset % PER_PAGE
    rows, skipped, total, seen, repeats = [], [], None, set(), 0
    for start in range(first, args.offset + args.limit, PER_PAGE):
        if total is not None and start >= total:
            break
        found, bad, count = read(get(address(query, start)), query, start, args.offset, args.limit)
        if total is not None and count != total:
            raise base.SourceChanged("the number of matches changed between pages")
        total = count
        for name, label in asked.items():
            if any(fold(label) not in map(fold, row[name]) for row in found):
                raise base.SourceChanged(f"the search returned documents outside the {name[:-1]} asked for ({label})")
        if any(row["date"] and ((since and row["date"] < args.since) or (until and row["date"] > args.until)) for row in found):
            raise base.SourceChanged("the search returned documents outside the dates asked for")
        skipped += bad
        rows += found
    if not rows and skipped:
        raise base.SourceChanged("none of the requested documents could be read for this search")
    kept = []
    for row in rows:
        key = row["url"] or (row["title"], row["date"])
        repeats += key in seen
        if key not in seen:
            seen.add(key)
            kept.append(row)
    meta = {**base.provenance(address(query, first), PUBLISHER, licence=LICENCE), "matched": total, "note": NOTE, **spellings(" ".join(args.words))}
    if not total:
        meta["no_match"] = "No document matched these exact words and filters. Try other forms of the words before saying nothing was published."
    if args.sort == "latest" and not args.offset and kept and kept[0]["date"]:
        meta["latest_data"] = kept[0]["date"]
    if any(row["url"] is None for row in kept):
        meta["no_link"] = "The site lists a document here without a link to it."
    if since or until:
        meta["undated"] = "Documents the site gives no date for are left out of a date search."
    if repeats:
        meta["repeats_left_out"] = repeats
    if args.offset + args.limit < total:
        meta["more"] = f"{total - args.offset - args.limit:,} more; use --offset {args.offset + args.limit}"
    return kept, base.mark_partial(meta, skipped)


def filters(_args):
    url = address({"q": "", "classification": "publication,guidance", "from": "", "to": ""}, 0)
    page = get(url)
    rows = [{"name": name, "kind": kind[:-1]} for kind in ("types", "topics") for name in menu(page, kind)]
    return rows, {**base.provenance(url, PUBLISHER, licence=LICENCE)}


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build_parser(), {"search": search, "filters": filters}, source_url=PAGE, publisher=PUBLISHER, licence=LICENCE,
                    title={"search": "title", "filters": "name"})


if __name__ == "__main__":
    raise SystemExit(main())
