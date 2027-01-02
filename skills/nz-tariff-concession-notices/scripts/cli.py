#!/usr/bin/env python3
"""New Zealand Customs tariff concession notices: list them, search their schedules, or read one."""
from __future__ import annotations

import re
from datetime import date
from urllib.parse import urlsplit

import customs
import nzfetch
import schedule

LIST = customs.SITE + "/business/tariffs/tariff-concession-notices"
TITLE = "Tariff concession notices"
KINDS = ("advertisement", "approval")
MOST = 40
NUMBER = re.compile(r"(?i)(?:notice|advertisement|approval)s?[ -](?:notice[ -])?(?:no\.?[ -])?(\d{1,2})[ -](20\d\d)")
BULK = "2022-12-22"


def day_text(iso: str) -> str:
    return f"{date.fromisoformat(iso):%d %B %Y}".lstrip("0")


def notices(notes: list[str]) -> tuple[list[dict], dict]:
    """Every listed notice with its kind and number, latest number first."""
    items, facts = customs.listing(LIST, TITLE, notes)
    if not items:
        raise customs.Changed("the list is empty, though Customs has published these notices every month since 2018")
    for item in items:
        found = NUMBER.search(item["title"]) or NUMBER.search(item["url"].rsplit("/", 1)[-1])
        title = item["title"].casefold()
        item["number"] = f"{found[2]}/{int(found[1]):02d}" if found else None
        item["kind"] = "advertisement" if "advertis" in title else "approval" if "approval" in title else "other"
    unnumbered = [item["title"] for item in items if not item["number"]]
    if unnumbered:
        facts["partial"] = True
        notes.append(f"{len(unnumbered)} notice(s) have no number in the title or address, so they sort last: {'; '.join(unnumbered[:5])}.")
    return sorted(items, key=lambda item: (item["number"] or "", item["published"] or ""), reverse=True), facts


def chosen(items: list[dict], args) -> list[dict]:
    if args.year and not any((item["number"] or "").startswith(str(args.year)) for item in items):
        years = sorted({item["number"][:4] for item in items if item["number"]})
        if any(not item["number"] for item in items):
            raise customs.Changed(f"cannot rule out {args.year} because some notice numbers are unreadable")
        raise customs.InputError(f"no listed notice is numbered in {args.year}. The list runs from {years[0]} to {years[-1]}")
    return [item for item in items if (not args.kind or item["kind"] == args.kind) and (not args.year or (item["number"] or "").startswith(str(args.year)))]


def entry_of(item: dict) -> dict:
    return {"number": item["number"], "kind": item["kind"], "title": item["title"], "published": item["published"], "url": item["url"]}


def listed(args):
    notes: list[str] = []
    items, facts = notices(notes)
    rows = [entry_of(item) for item in chosen(items, args)]
    facts["notes"] = notes
    if any(row["published"] == BULK for row in rows):
        notes.append("Notices published 2022-12-22 were loaded together. The date each was made is inside it: use read.")
    return customs.capped(rows, args.limit, facts), facts


def opened(item: dict) -> dict:
    """One notice's schedule, or the reason it cannot be read."""
    try:
        found = schedule.read(customs.fetch(item["url"]))
    except schedule.Unread as exc:
        found = {"number": None, "dated": None, "objections_close": None, "rows": [], "problems": [str(exc)]}
    if not found["rows"] and not found["problems"]:
        found["problems"] = ["no schedule that can be read"]
    return found


def date_notes(item: dict, found: dict) -> list[str]:
    name, notes = f"{item['kind'].capitalize()} {item['number'] or item['title']}", []
    if found["number"] and item["number"] and found["number"] != item["number"]:
        notes.append(f"{name} calls itself {found['number']} inside the document.")
    if item["kind"] == "advertisement" and found["rows"] and not found["objections_close"]:
        notes.append(f"{name} prints no closing date for objections that can be read, so it is null.")
    if found["dated"] and found["objections_close"] and found["objections_close"] < found["dated"]:
        notes.append(f"{name} prints a closing date for objections ({day_text(found['objections_close'])}) before its own date "
                     f"({day_text(found['dated'])}), which looks like a misprint. Ask Customs for the right date.")
    return notes


def digits(item: str) -> str:
    return re.sub(r"\D", "", item) if re.fullmatch(r"(?:Chap(?:ter)? )?\d[\d.]*", item) else ""


def matches(row: dict, args) -> bool:
    if args.item and not any(d.startswith(args.item) or args.item.startswith(d) for d in map(digits, row["tariff_items"]) if d):
        return False
    return all(customs.has_words(word, " ".join([row["goods"] or "", row.get("applicant") or "", row["reference"]])) for word in args.words)


def search(args):
    if not args.words and not args.item:
        raise customs.InputError("give words to look for, a tariff item with --item, or both")
    notes: list[str] = []
    items, facts = notices(notes)
    pool = chosen(items, args)
    rows, unread, partly, warned, missed = [], [], [], [], 0
    for item in pool[:args.notices]:
        name = f"{item['kind']} {item['number'] or item['title']}"
        try:
            found = opened(item)
        except (nzfetch.FetchError, nzfetch.WrongPage) as exc:
            missed += 1
            if missed > 2 or isinstance(exc, nzfetch.Blocked) or item is pool[0]:
                raise  # one lost document is named, but a site that has stopped answering is an error
            unread.append(f"{name} (did not download) {item['url']}")
            continue
        if not found["rows"]:
            unread.append(f"{name} ({found['problems'][0]}) {item['url']}")
        elif found["problems"]:
            partly.append(f"{name} ({found['problems'][0]}) {item['url']}")
        hits = [row for row in found["rows"] if matches(row, args)]
        if hits:
            warned += date_notes(item, found)
        rows += [{"number": item["number"], "kind": item["kind"], "dated": found["dated"], "objections_close": found["objections_close"], **row,
                  "url": item["url"]} for row in hits]
    searched = pool[:args.notices]
    if searched and len(unread) == len(searched):
        raise customs.Changed(f"none of the selected schedules could be read: {'; '.join(unread)}")
    if not searched:
        notes.append("No listed notice is of that kind and year, so none was opened.")
    else:
        notes.append(f"Attempted {len(searched)} of {len(pool)} notices that fit, from {searched[0]['number']} back to {searched[-1]['number']}."
                     + (f" The older {len(pool) - len(searched)} were not searched: use --year, --kind or a higher --notices." if len(pool) > len(searched) else ""))
    if unread:
        notes.append(f"{len(unread)} notice(s) could not be read, so open them yourself: {'; '.join(unread)}.")
    if partly:
        notes.append(f"{len(partly)} notice(s) were read only in part: {'; '.join(partly)}.")
    if not rows and searched:
        notes.append("No match in these notices does not mean there is no concession: older ones are not all here.")
    facts.update(notes=notes + warned, notices_fitting=len(pool), notices_opened=len(searched) - missed, notices_unread=len(unread),
                 partial=bool(facts.get("partial") or unread or partly), not_searched=len(pool) - len(searched) + missed)
    return customs.capped(rows, args.limit, facts), facts


def read(args):
    parts = urlsplit(args.address if "://" in args.address else customs.SITE + "/" + args.address.lstrip("/"))
    if parts.scheme != "https" or parts.netloc.lower() not in customs.HOSTS or not re.fullmatch(r"/media/[a-z0-9]+/[A-Za-z0-9._-]+\.pdf", parts.path):
        raise customs.InputError("give the address of one notice's PDF, as list or search prints it")
    notes: list[str] = []
    items, facts = notices(notes)
    item = next((item for item in items if item["url"] == customs.SITE + parts.path), None)
    if not item:
        raise customs.InputError("that document is not in Customs' current list of tariff concession notices. Use list again")
    found = opened(item)
    if not found["rows"]:
        error = customs.Changed(f"the notice cannot be read as text ({'; '.join(found['problems'][:3])}). Open the document itself")
        error.url = item["url"]
        raise error
    notes += date_notes(item, found)
    if found["problems"]:
        notes.append(f"{len(found['problems'])} part(s) of the notice could not be read: {'; '.join(found['problems'][:10])}.")
    if any("applicant" in row and not row["applicant"] for row in found["rows"]):
        notes.append("An applicant that is not plainly an organisation is left out. The document names them.")
    facts = {"source_url": item["url"], "listed_on": LIST, "notes": notes, "partial": bool(found["problems"]), "skipped": len(found["problems"]),
             "entries": len(found["rows"]), "latest_data": found["dated"] or item["published"]}
    entries = customs.capped(found["rows"], args.limit, facts)
    facts["total"] = 1
    return [{**entry_of(item), "dated": found["dated"], "objections_close": found["objections_close"], "entries": entries}], facts


def line(row: dict) -> str:
    out = [f"{', '.join(row['tariff_items']) or '(no tariff item printed)'}  {row['goods'] or '(goods not read)'}".replace("\n", "\n    "),
           f"    {row['decision'] or 'schedule not named'} | ref {row['reference']}" + (f" | {row['category_meaning']}" if row["category_meaning"] else "")]
    if row.get("applicant"):
        out.append(f"    Applicant: {row['applicant']}")
    facts = [f"{label} {row[key]}" for label, key in (("duty", "duty_normal"), ("preferential", "duty_preferential"),
                                                      ("from", "effective_from"), ("to", "effective_to")) if row.get(key)]
    return "\n".join(out + (["    " + ", ".join(facts)] if facts else []))


def show(row: dict) -> str:
    head = f"{row['kind'].capitalize()} {row['number'] or ''}".strip()
    dates = (f", dated {row['dated'] or 'not read'}" if "dated" in row else "") + (f", objections close {row['objections_close']}" if row.get("objections_close") else "")
    if "entries" in row:
        return "\n\n".join([f"{head}{dates}\n{row['title']}", *map(line, row["entries"])])
    if "reference" in row:
        return f"{line(row)}\n    {head}{dates}\n    {row['url']}"
    return f"{head}  {row['title']}\n  published {row['published'] or 'not stated'}\n  {row['url']}"


def year(value: str) -> int:
    if not re.fullmatch(r"20\d\d", value):
        raise customs.argparse.ArgumentTypeError("give a year as YYYY")
    return int(value)


def tariff_item(value: str) -> str:
    if not re.fullmatch(r"\d{2}(\.?\d{2}(\.?\d{2}(\.?\d{2})?)?)?", value):
        raise customs.argparse.ArgumentTypeError("give 2, 4, 6 or 8 digits, such as 8479.89 or 8479.89.90")
    return value.replace(".", "")


def few(value: str) -> int:
    if customs.positive(value) > MOST:
        raise customs.argparse.ArgumentTypeError(f"at most {MOST} notices are opened at once")
    return int(value)


def main(argv=None) -> int:
    parser = customs.Parser(prog="cli.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    every = sub.add_parser("list", help="the notices, latest first")
    every.set_defaults(handler=listed)
    find = sub.add_parser("search", help="open recent notices and find goods, an applicant, a reference or a tariff item")
    find.add_argument("words", nargs="*", type=customs.words)
    find.add_argument("--item", type=tariff_item, help="tariff item or heading, such as 8479.89")
    find.add_argument("--notices", type=few, default=12, help=f"how many notices to open, latest first (up to {MOST})")
    find.set_defaults(handler=search)
    for command in (every, find):
        command.add_argument("--kind", choices=KINDS)
        command.add_argument("--year", type=year, help="the year in the notice's number")
        command.add_argument("--limit", type=customs.positive, default=25)
    one = sub.add_parser("read", help="every row in one notice")
    one.add_argument("address", help="the PDF's address, as printed by list or search")
    one.add_argument("--limit", type=customs.positive, default=200)
    one.set_defaults(handler=read)
    for command in (every, find, one):
        command.add_argument("--json", action="store_true")
    return customs.run(argv, parser, LIST, show)


if __name__ == "__main__":
    raise SystemExit(main())
