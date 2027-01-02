#!/usr/bin/env python3
"""New Zealand excise rates for alcohol and tobacco, and the alcohol levy, from Customs' yearly notices."""
from __future__ import annotations

import argparse
import re
from datetime import datetime

import customs

NOTICES = customs.SITE + "/about-us/news/important-notices"
ARCHIVE = customs.SITE + "/about-us/news/important-notices-archive"
FIRST_YEAR = 2020
KINDS = {"alcohol": "alcohol", "alcohol-levy": "alcohol", "tobacco": "tobacco"}
DATE = re.compile(r"\d{1,2} (?:January|February|March|April|May|June|July|August|September|October|November|December) \d{4}")
RATE = re.compile(r"(\$)? ?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?) ?(cents)? ?(per [a-z0-9][^$]*)?", re.I)

LEVY = re.compile(r"(?i)\b(levy|HPA|class)\b")


def year(value: str) -> int:
    if not re.fullmatch(r"\d{4}", value) or int(value) < FIRST_YEAR:
        raise argparse.ArgumentTypeError(f"must be a year from {FIRST_YEAR}")
    return int(value)


def iso(text: str) -> str:
    return datetime.strptime(text, "%d %B %Y").date().isoformat()


def archived(wanted: int) -> list[dict]:
    """One archived year's notices, newest first. The page gives no dates. A year with no page yet has none."""
    url = f"{ARCHIVE}/important-notices-archive-{wanted}"
    try:
        page = customs.page(url, f"Important notices - {wanted}")
    except customs.nzfetch.FetchError as exc:
        if exc.status == 404 and wanted >= customs.nz_now().year - 1:
            return []
        raise
    except customs.Changed as exc:
        exc.url = url
        raise
    items = [{"title": customs.text_of(node), "published": None, "url": customs.urljoin(url, node.get("href"))} for node in page.find("a")]
    items = [item for item in items if item["url"].startswith(url + "/")]
    if not items:
        error = customs.Changed(f"the {wanted} archive page lists no notices")
        error.url = url
        raise error
    return items


def fits(item: dict, kind: str) -> bool:
    text = customs.fold(item["title"] + " " + item["url"].rsplit("/", 1)[1])
    return KINDS[kind] in text and bool(re.search(r"\b(rates?|excise|levy|duty)\b", text)) and "manufacture" not in text


def money(cell: str, heading: str) -> dict:
    """The printed rate, and its parts when they are plain."""
    found = RATE.fullmatch(cell)
    out = {"printed": cell, "amount": None, "money_unit": None, "per": None}
    if not found:
        return out
    held = re.search(r"\(((?:cents )?per [a-z ]+)\)", heading)
    per = found[4] or (held[1].removeprefix("cents ") if held else None)
    cents = bool(found[3] or (held and held[1].startswith("cents ")))
    unit = "unclear: printed with both $ and cents" if found[1] and cents else "dollars" if found[1] else "cents" if cents else "not stated"
    return {**out, "amount": found[2].replace(",", ""), "money_unit": unit, "per": per.removeprefix("per ").removeprefix("Per ") if per else None}


def is_head(row: list[str]) -> bool:
    return any(DATE.search(re.sub(r"(?<=from)(?=\d)", " ", cell)) for cell in row) and not any(RATE.fullmatch(cell) for cell in row)


def read_table(rows: list[list[str]], section: str | None) -> list[dict]:
    """Each line of a rate table with every rate column under its own heading."""
    out, head, start = [], [], 0
    for row in rows:
        if is_head(row):
            head = [re.sub(r"(?<=from)(?=\d)", " ", cell) for cell in row]
            start = next(i for i, cell in enumerate(head) if DATE.search(cell) or re.search(r"(?i)\brates?\b", cell))
            continue
        if not head or len(row) != len(head) or not any(RATE.fullmatch(cell) for cell in row[start:]):
            if head and any(row):
                out.append({"unread": " | ".join(row)})
            continue
        labels = [cell for i, cell in enumerate(row[:start]) if cell and cell not in row[:i]]
        columns = []
        for heading, cell in zip(head[start:], row[start:]):
            begins = re.search(r"(?i)from\)? (" + DATE.pattern + ")", heading)
            ends = re.search(r"(?i)to (" + DATE.pattern + ")", heading)
            columns.append({"heading": heading, "starts": iso(begins[1]) if begins else None, "ends": iso(ends[1]) if ends else None, **money(cell, heading)})
        out.append({"applies_to": ": ".join(labels) or None, "text_above": section, "levy": bool(LEVY.search(" ".join([section or "", *head]))), "rates": columns})
    return out


def read_notice(item: dict, kind: str) -> dict:
    """The rate lines of one kind in one notice, with its other text."""
    try:
        page = customs.Page(customs.fetch(item["url"]).decode("utf-8", "replace"), item["url"])
        lines = [line for block in page.body() for line in customs.lines_of(block, item["url"])]
        if not lines:
            raise customs.Changed("the notice has no text that can be read")
    except customs.Changed as exc:
        exc.url = item["url"]
        raise
    tables = [customs.grid(node, across=False) for block in page.body() for node in block.walk() if node.tag == "table"]
    found, text, section, at = [], [], None, 0
    while at < len(lines):
        line = lines[at]
        if line["kind"] == "row" and tables:
            rows = tables.pop(0)
            found += read_table([row for row in rows if any(row)], section)
            at += sum(any(row) for row in rows)
            continue
        if line["kind"] != "row":
            section = line["text"] if len(line["text"]) < 160 else None
            text.append(line)
        at += 1
    # A notice about the levy alone can hold a second table whose own headings do not say so.
    only_levy = bool(LEVY.search(page.title)) and not re.search(r"(?i)excise", page.title)
    rows = [row for row in found if "unread" not in row and (row.pop("levy") or only_levy) == (kind == "alcohol-levy")]
    links = [link for block in page.body() for link in customs.links_of(block, item["url"]) if re.search(r"(?i)\border\b|legislation", link["text"] + link["url"])]
    return {**item, "page_updated": page.updated, "rows": rows, "unread": [row["unread"] for row in found if "unread" in row],
            "text": customs.written(text), "links": links}


def starts(notice: dict) -> list[str]:
    return [rate["starts"] for row in notice["rows"] for rate in row["rates"] if rate["starts"]]


def rates(args):
    now, notes = customs.nz_now(), []
    if args.year and args.year > now.year + 1:
        raise customs.InputError(f"--year {args.year} is too far ahead for a published rate")
    items, facts = customs.listing(NOTICES, "Important notices", notes)
    places = [items] if not args.year or args.year >= now.year - 1 else []
    # The current page restarts each January, so the last notice may already be in the archive.
    years = [args.year, args.year - 1] if args.year else [now.year, now.year - 1, now.year - 2]
    chosen, looked, bare = None, [], []
    for place in [*places, *(y for y in years if y <= now.year)]:
        candidates = [item for item in (archived(place) if isinstance(place, int) else place) if fits(item, args.kind)]
        for item in candidates:
            notice = read_notice(item, args.kind)
            looked.append(item["url"])
            if not notice["rows"]:
                bare.append(notice)
            elif starts(notice) and (not args.year or max(starts(notice)).startswith(str(args.year))):
                chosen = notice
                break
        if chosen:
            break
    if not chosen:
        if args.year:
            raise customs.InputError(f"no {args.kind} rates starting in {args.year} were found in Customs' notices")
        error = customs.Changed(f"no {args.kind} rate table was found in Customs' notices ({len(looked)} opened)")
        error.url = looked[-1] if looked else NOTICES
        raise error
    today, first = now.date().isoformat(), max(starts(chosen))
    # On a January rollover the previous year's notices may be missing from both lists.
    month = 1 if args.kind == "tobacco" else 7
    expected = now.date().replace(year=now.year - (now.month < month), month=month, day=1)
    if not args.year and first < expected.isoformat():
        facts["partial"] = True
        notes.append(f"The latest table found starts {first}, before the usual {expected} adjustment. "
                     "Current rates are not confirmed. Do not quote this table as current.")
    if first > today:
        notes.append(f"The rates starting {first} are not in force yet. Check the earlier column and its dates before quoting a rate.")
    if args.kind == "tobacco" and bare:
        notes.append(f"Another tobacco notice has no rate table and may matter: {'; '.join(n['title'] + ' ' + n['url'] for n in bare[:3])}")
    if any(row["applies_to"] is None for row in chosen["rows"]):
        notes.append("This notice printed no product or strength beside its rates, so applies_to is null. Do not guess it from the order.")
    columns = [rate for row in chosen["rows"] for rate in row["rates"]]
    if any((rate["money_unit"] or "").startswith("unclear") for rate in columns):
        notes.append("Customs printed these rates with both a dollar sign and the word cents. Quote them as printed and check the legal order.")
    odd = [rate["printed"] or "an empty cell" for rate in columns if rate["amount"] is None]
    if odd or chosen["unread"]:
        notes.append(f"{len(odd) + len(chosen['unread'])} cell(s) or line(s) could not be read as a rate: {'; '.join([*odd, *chosen['unread']][:5])}.")
    midnight = re.search(r"after midnight on (" + DATE.pattern + ")", chosen["text"])
    if midnight and iso(midnight[1]) in starts(chosen):
        notes.append(f"The table says from {midnight[1]} but the text says after midnight on {midnight[1]}. Ask Customs about goods released that day.")
    if not any("GST" in rate["heading"] for rate in columns):
        notes.append("The notice does not say whether these rates include GST.")
    rows = [{**row, "url": chosen["url"]} for row in chosen["rows"]]
    facts = {"source_url": chosen["url"], "found_from": NOTICES, "notice_title": chosen["title"], "notice_published": chosen["published"],
             "page_updated": chosen["page_updated"], "latest_data": chosen["published"] or (chosen["page_updated"] or "")[:10] or None,
             "rates_start": first, "notice_text": chosen["text"], "links": chosen["links"], "total": len(rows),
             "skipped": len(chosen["unread"]), "partial": bool(odd or chosen["unread"] or facts["partial"]), "notes": notes}
    return rows, facts


def show(row: dict) -> str:
    out = [row["applies_to"] or f"(no product or strength printed) {row['text_above'] or ''}"]
    return "\n".join(out + [f"  {rate['printed'] or '(empty)'}  [{rate['heading']}]" for rate in row["rates"]])


def main(argv=None) -> int:
    parser = customs.Parser(prog="cli.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for kind, about in (("alcohol", "excise duty on alcohol by strength"), ("alcohol-levy", "the Pae Ora (Healthy Futures) alcohol levy"),
                        ("tobacco", "excise duty on tobacco products")):
        command = sub.add_parser(kind, help=about)
        command.add_argument("--year", type=year, help="rates that started in this year (the newest if left out)")
        command.add_argument("--json", action="store_true")
        command.set_defaults(handler=rates, kind=kind)
    return customs.run(argv, parser, NOTICES, show)


if __name__ == "__main__":
    raise SystemExit(main())
