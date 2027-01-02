#!/usr/bin/env python3
"""Search LINZ's register of Public Works Act notices and read one notice."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

HOST = "www.linz.govt.nz"
REGISTER = "https://www.linz.govt.nz/our-work/crown-property-management/public-works-act-notices"
OWNER = "Toitū Te Whenua Land Information New Zealand"
LICENCE = "CC BY 4.0 unless otherwise specified"
CHANGED = "source schema changed: "
CAUTION = ("Notices are current as of the date of publication, however these may be superseded, withdrawn or may expire over time. "
           "(LINZ) A notice that is not on this register may still exist.")
CONTACT = re.compile(r"\S+@\S+\.\w+|(?:\+64|\b0)[\s()-]*\d(?:[\s()-]*\d){6,9}\b")
MARKER = "[Contact paragraph left out. It is on the notice page.]"
DETAIL_MARKER = "[contact detail left out]"
MAX_PAGES = 20
COLUMNS = ["Address or Project", "Type of notice", "District", "Date published"]


class InputError(ValueError):
    pass


class SourceError(Exception):
    def __init__(self, code: int, message: str, retry_after: str | None = None, missing: bool = False):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after
        self.missing = missing


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def build_parser() -> Parser:
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    listing = sub.add_parser("list", help="list or search the register", allow_abbrev=False)
    listing.add_argument("words", nargs="?", help="words in the project, address, type or district")
    listing.add_argument("--district", help="a LINZ land district, such as 'North Auckland'")
    listing.add_argument("--type", help="a notice type, or words in it, such as 'proclamation'")
    show = sub.add_parser("show", help="read one notice", allow_abbrev=False)
    show.add_argument("id", help="the notice id from list, such as 2026119")
    for one in (listing, show):
        one.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def plain(value: str) -> str:
    """For matching: case, macrons, apostrophes and punctuation do not matter."""
    value = unicodedata.normalize("NFKD", value.replace("’", "").replace("'", ""))
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in value if not unicodedata.combining(c)).casefold()))


SHORT = {"rd": "road", "st": "street", "ave": "avenue", "dr": "drive", "tce": "terrace", "hwy": "highway", "pl": "place",
         "ln": "lane", "cres": "crescent", "pde": "parade"}


def terms(value: str) -> list[str]:
    """Search words with road types written out, so that "Station Rd" and "Station Road" are the same."""
    return [SHORT.get(word, word) for word in re.sub(r"\bsh ?(\d+)\b", r"state highway \1", plain(value)).split()]


def holds(row: dict, wanted: list[str]) -> bool:
    """Every search word starts a word of the row. A number must be the whole number."""
    present = terms(" ".join(filter(None, (row["project"], row["notice_type"], row["district"]))))
    return all(any(word == one or (word.isalpha() and one.startswith(word)) for one in present) for word in wanted)


def published(value: str) -> str | None:
    try:
        found = datetime.strptime(value, "%d %B %Y").date()
    except ValueError:
        return None
    return found.isoformat() if found <= nztime.now().date() else None


def open_page(markup: str):
    try:
        empty_page.whole_list(markup)
        return empty_page.read(markup)
    except ValueError as exc:
        raise SourceError(6, f"{CHANGED}{exc}") from None


def words_of(page, node) -> str:
    return " ".join(page.lines(node, certain=True))


def cells(page, row) -> list:
    return [node for node in row.children if not isinstance(node, str) and node.tag in ("td", "th")]


def carries_on(markup: str, number: int) -> bool:
    """Whether this page of the register links to the next one."""
    try:
        link = empty_page.next_page(markup, current=number)
        if link and re.search(rf"[?&]page={number}(?:&|$)", link):  # Drupal counts from 0
            empty_page.loaded(markup)
            return True
        empty_page.whole_list(markup, current=number)
    except ValueError as exc:
        raise SourceError(6, f"{CHANGED}{exc}") from None
    return False


def parse_register(markup: str, number: int = 1) -> tuple[list[dict], dict, list[str], bool]:
    more = carries_on(markup, number)
    page = empty_page.read(markup)
    if [words_of(page, node) for node in page.find("h1")] != ["Public Works Act notices"]:
        raise SourceError(6, CHANGED + "this is not the Public Works Act notices register")
    choices = {}
    for key, field in (("district", "notice_district"), ("type", "notice_type_id")):
        boxes = page.find(f'main select[name="{field}"]')
        if len(boxes) != 1 or [value for value, _ in page.field(field)] != ["All"]:
            raise SourceError(6, CHANGED + "the register's search form is missing or already filtered")
        choices[key] = ["".join(c for c in one.children if isinstance(c, str)).strip()
                        for one in boxes[0].walk() if one.tag == "option" and one.get("value") != "All"]
    tables = page.find("main table")
    if not tables and [value for value, _ in page.field("keyword_search")] == [""]:
        try:
            empty_page.no_failure(markup)
        except ValueError as exc:
            raise SourceError(6, f"{CHANGED}{exc}") from None
        return [], choices, [], False
    if len(tables) != 1:
        raise SourceError(6, CHANGED + "expected one table of notices")
    lines = [node for node in tables[0].walk() if node.tag == "tr"]
    heads = [words_of(page, node) for node in cells(page, lines[0])] if lines else []
    if len(heads) != 4 or not all(head.startswith(name) for head, name in zip(heads, COLUMNS)):
        raise SourceError(6, CHANGED + "the register's columns are different")
    rows, warnings = [], []
    for index, line in enumerate(lines[1:], 1):
        boxes = cells(page, line)
        values = [words_of(page, node) for node in boxes]
        links = [node.get("href") for box in boxes[:1] for node in box.walk() if node.tag == "a"]
        link = re.fullmatch(r"(?:https://www\.linz\.govt\.nz)?/our-work/crown-property-management/public-works-act-notices/([\w-]+)/?", links[0]) if len(links) == 1 else None
        date = published(values[3]) if len(values) == 4 else None
        if not link or len(values) != 4 or not values[0]:
            warnings.append(f"Row {index} could not be read and was left out: {' | '.join(values)[:160] or 'blank'}")
            continue
        absent = [name for name, value in (("type", values[1]), ("district", values[2]), ("date", date)) if not value]
        if absent:
            warnings.append(f"Notice {link[1]}: {', '.join(absent)} missing or not understood in: {' | '.join(values)[:160]}")
        rows.append({"id": link[1], "project": values[0], "notice_type": values[1] or None, "district": values[2] or None,
                     "published": date, "url": f"{REGISTER}/{link[1]}"})
    if not rows:
        raise SourceError(6, CHANGED + "no notice in the register could be read")
    return rows, choices, warnings, more


def read_register() -> tuple[list[dict], dict, list[str]]:
    """Every page of the register. A later page that fails leaves the earlier ones, with a warning."""
    rows, choices, warnings, more = parse_register(fetch(REGISTER))
    number = 1
    while more:
        if number == MAX_PAGES:
            warnings.append(f"Only the first {MAX_PAGES} pages of the register were read")
            break
        number += 1
        try:
            found, _, problems, more = parse_register(fetch(f"{REGISTER}?page={number - 1}"), number)
        except SourceError as exc:
            warnings.append(f"Page {number} of the register and any after it could not be read: {exc}")
            break
        known = {row["id"] for row in rows}
        rows += [row for row in found if row["id"] not in known]
        warnings += [f"Page {number}: {problem}" for problem in problems]
    return rows, choices, warnings


def choose(value: str, options: list[str], name: str) -> list[str]:
    """The published choices a filter means: the exact one, or every one that holds its words."""
    wanted = plain(value)
    exact = [one for one in options if plain(one) == wanted]
    found = exact or [one for one in options if wanted and f" {wanted} " in f" {plain(one)} "]
    if not found or (name == "district" and len(found) > 1):
        raise InputError(f"Unknown {name} {value!r}. LINZ uses: {', '.join(options)}")
    return found


def table(page, node, heading: str | None) -> dict | None:
    lines = [[words_of(page, box) for box in cells(page, row)] for row in node.walk() if row.tag == "tr"]
    caption = next((words_of(page, one) for one in node.walk() if one.tag == "caption"), None)
    if lines and not any(one.tag == "th" for one in node.walk()):
        # Without heading cells the first row is land like the others, so it must not become the column names.
        lines.insert(0, [f"Column {index}" for index in range(1, len(lines[0]) + 1)])
    if len(lines) < 2 or len(set(map(len, lines))) != 1 or not all(lines[0]) or len(set(lines[0])) != len(lines[0]):
        return None
    return {"heading": heading, "caption": caption, "columns": lines[0], "rows": [dict(zip(lines[0], line)) for line in lines[1:]]}


def parse_notice(markup: str, notice_id: str) -> tuple[dict, list[str]]:
    # The body carries the class "hide", although its text is part of the page that is sent.
    page = open_page(re.sub(r'class="hide notice__body"', 'class="notice__body"', markup))
    articles, titles = page.find("main article.notice"), page.find("main h1")
    crumbs = [node.get("href").rstrip("/").rpartition("/")[2] for node in page.find("main ol.breadcrumb a[href]")]
    if len(articles) != 1 or len(titles) != 1 or not crumbs or crumbs[-1] != notice_id:
        raise SourceError(6, CHANGED + f"the reply is not notice {notice_id}")
    title = words_of(page, titles[0])
    facts = {}
    for item in page.find("main div.meta-grid__item"):
        parts = {kind: words_of(page, node) for node in item.walk() for kind in ("label", "value") if f"meta-grid__{kind}" in node.classes()}
        facts[parts.get("label")] = parts.get("value") or None
    stamps = page.find("main div.notice__field-issue-date time[datetime]")
    date = stamps[0].get("datetime")[:10] if len(stamps) == 1 else ""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) or date > nztime.now().date().isoformat():
        raise SourceError(6, CHANGED + f"notice {notice_id} has no valid publication date")
    bodies = page.find("main div.notice__body")
    if len(bodies) != 1:
        raise SourceError(6, CHANGED + f"the wording of notice {notice_id} could not be found")
    warnings, text, schedules, left_out, heading = [], [], [], 0, None
    for node in bodies[0].walk():
        if node.tag == "table":
            found = table(page, node, heading)
            if found:
                schedules.append(found)
                text.append(f"[Table: {found['caption'] or heading or 'schedule'}. See schedules.]")
            else:
                warnings.append(f"A table under {heading or 'no heading'!r} could not be read. Use the notice page.")
                text.append("[Table that could not be read. It is on the notice page.]")
        if node.tag not in ("p", "li", "h2", "h3", "h4", "h5") or node.inside("table") or (node.tag == "p" and node.parent.inside("li")):
            continue
        # A list item keeps its own words. Items nested in it follow on their own.
        words = " ".join(page.lines(node, certain=True, skip=lambda one: one is not node and one.tag in ("ul", "ol")))
        if not words:
            continue
        if node.tag.startswith("h"):
            heading = words
        if CONTACT.search(words):
            left_out += 1
            # How and when to object must survive an email address in the same paragraph.
            words = CONTACT.sub(DETAIL_MARKER, words) if re.search(r"\bobject", words, re.I) else MARKER
        text.append(words)
    if not text:
        raise SourceError(6, CHANGED + f"notice {notice_id} has no wording")
    if any(isinstance(child, str) and child.strip() and not node.inside("p", "li", "h2", "h3", "h4", "h5", "table")
           for node in bodies[0].walk() for child in node.children):
        warnings.append("Some wording is laid out in a way this skill does not read. Use the notice page.")
    intro = page.find("main div.notice__field-intro-text")
    kind, _, project = title.partition(" – ")
    record = {
        "id": notice_id, "title": title, "notice_type": kind if project else None, "project": project or title,
        "published": date, "district": facts.get("District"), "process": facts.get("Process"),
        "section": facts.get("Section of the Act/Bill"),
        "summary": words_of(page, intro[0]) if intro else None,
        "schedules": schedules, "text": text, "contact_paragraphs_left_out": left_out, "url": f"{REGISTER}/{notice_id}",
    }
    absent = [key for key in ("district", "process", "section") if not record[key]]
    if absent:
        warnings.append(f"Not stated on the notice page: {', '.join(absent)}")
    return record, warnings


def fetch(url: str) -> str:
    try:
        return nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000, same_page=True)
    except nzfetch.Blocked as exc:
        raise SourceError(4, str(exc), exc.retry_after) from exc
    except nzfetch.UnexpectedReply as exc:
        raise SourceError(6, f"{CHANGED}{exc}", missing=getattr(exc, "status", None) == 404) from exc
    except nzfetch.FetchError as exc:
        raise SourceError(5, f"network error: {exc}", exc.retry_after) from exc
    except nzfetch.WrongPage as exc:
        if "answered HTTP 202" in str(exc):
            raise SourceError(4, "network error: LINZ blocked this request with an empty reply (HTTP 202). Try again later.") from exc
        raise SourceError(6, f"{CHANGED}{exc}") from exc


def run(argv: list[str]) -> dict:
    url = REGISTER
    meta = provenance(url, OWNER, licence=LICENCE)
    try:
        args = cli_args.parse(build_parser(), argv)
        if args.command == "show":
            if not re.fullmatch(r"\d{5,9}", args.id):
                raise InputError(f"{args.id!r} is not a notice id. Use the id from list, such as 2026119")
            url = f"{REGISTER}/{args.id}"
            meta["source_url"] = url
            try:
                record, warnings = parse_notice(fetch(url), args.id)
            except SourceError as exc:
                if exc.missing:
                    raise InputError(f"LINZ has no notice {args.id} (HTTP 404)") from None
                raise
            meta = provenance(url, OWNER, licence=LICENCE, latest_data=record["published"])
            meta.update(caution=CAUTION, partial=bool(warnings), warnings=warnings, total=1)
            return result_envelope([record], meta)
        if args.words and not plain(args.words):
            raise InputError("Give a word or number to search for")
        rows, choices, warnings = read_register()
        chosen = [row for row in rows if holds(row, terms(args.words or ""))]
        for key, column in (("district", "district"), ("type", "notice_type")):
            value = getattr(args, key)
            if value:
                allowed = [plain(one) for one in choose(value, choices[key], key)]
                chosen = [row for row in chosen if row[column] and plain(row[column]) in allowed]
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except SourceError as exc:
        return error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after)
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=max((row["published"] for row in rows if row["published"]), default=None))
    if not rows:
        warnings.append("The register shows no notices at all today")
    meta.update(caution=CAUTION, partial=bool(warnings and rows), warnings=warnings, listed=len(rows), total=len(chosen))
    return result_envelope(chosen, meta)


def print_text(data: dict) -> None:
    meta = data["meta"]
    if "listed" in meta:
        print(f"{meta['total']} of {meta['listed']} notices on the register")
        for row in data["results"]:
            print(" | ".join(row[key] or "not stated" for key in ("id", "published", "notice_type", "district", "project")) + f"\n  {row['url']}")
    else:
        row = data["results"][0]
        print(row["title"])
        print(f"Published {row['published']}. District: {row['district']}. Process: {row['process']}. Section: {row['section']}")
        for line in row["text"]:
            print(f"  {line}")
        for block in row["schedules"]:
            print(" - ".join(filter(None, (block["heading"], block["caption"]))) or "Schedule")
            for item in block["rows"]:
                print("  " + "; ".join(f"{key}: {value}" for key, value in item.items()))
        print(row["url"])
    for warning in meta["warnings"]:
        print("Warning:", warning)
    print(meta["caution"])
    print(f"Source: {OWNER}, {LICENCE}. {meta['source_url']} Retrieved {meta['retrieved_at']}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    data = run(argv)
    error = data.get("error")
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        print_text(data)
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main())
