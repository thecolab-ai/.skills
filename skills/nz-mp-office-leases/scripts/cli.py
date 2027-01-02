#!/usr/bin/env python3
"""MPs' electorate and community offices leased from related parties, as disclosed by New Zealand's Parliament."""
from __future__ import annotations

import re
import sys

from source import Invalid, Parser, Source, add_json, day, emit, has, plain, within, words

HOST = "www.parliament.nz"
URL = "https://www.parliament.nz/en/mps-and-electorates/member-eco-lease-disclosures/"
SOURCE = Source(URL, "New Zealand Parliament (Parliamentary Service)", {HOST}, "CC BY 4.0, https://www.parliament.nz/Copyright")
PAGE = re.compile(r"/en/mps-and-electorates/member-eco-lease-disclosures/[a-z0-9-]*disclosure[a-z0-9-]*/")
COLUMNS = ("member", "office address", "landlord a related party", "type of related party",
           "independent market assessment", "actual paid")
SCOPE = ("Only offices leased from a landlord related to the member are disclosed, not every MP's office. "
         "A listing is a routine disclosure and does not by itself mean that anything is wrong.")


def disclosures() -> tuple[list[dict], list[str]]:
    """Every disclosure in the index, newest first."""
    out, skipped = [], []
    for table in SOURCE.page(URL).find("table.table--list"):
        for row in within(table, "tr"):
            cells, links = within(row, "td"), within(row, "a")
            if len(cells) != 2 or not links:
                if cells:
                    skipped.append(f"index entry {words(row)}")
                continue
            title, link = words(links[0]), links[0].get("href")
            as_at = day(title)
            if not as_at or not PAGE.fullmatch(link):
                skipped.append(f"index entry {title or link}")
            elif as_at not in [d["as_at"] for d in out]:
                out.append(dict(as_at=as_at, title=title, listed_date=day(words(cells[1])), page_url=f"https://{HOST}{link}"))
    if not out:
        raise ValueError("the index lists no lease disclosures")
    return sorted(out, key=lambda d: d["as_at"], reverse=True), skipped


def grid(table) -> list[list[str]]:
    """The table's text with cells that span several rows repeated on each of them."""
    rows, held = [], {}
    for row in within(table, "tr"):
        cells = [c for c in row.children if not isinstance(c, str) and c.tag in ("td", "th")]
        line, col = [], 0
        while cells or col in held:
            if col in held:
                text, left = held.pop(col)
                line.append(text)
                if left > 1:
                    held[col] = (text, left - 1)
                col += 1
                continue
            cell = cells.pop(0)
            wide, deep = (int(cell.get(k) or 1) for k in ("colspan", "rowspan"))
            for _ in range(wide):
                line.append(words(cell))
                if deep > 1:
                    held[col] = (words(cell), deep - 1)
                col += 1
        rows.append(line)
    if held:
        raise ValueError("the table ends inside a merged cell")
    return rows


def money(text: str, notes: dict[str, str]) -> tuple[int | float | None, str | None]:
    """A printed amount, and anything printed beside it such as "Market Valuation Requested"."""
    found = re.match(r"\$\s*(\d{1,3}(?:,\d{3})+|\d+)(\.\d\d)?(?![\d,.])", text)
    rest = text[found.end():].strip() if found else text
    if "$" in rest or not found and (not rest or re.search(r"\d{3,}", re.sub(r"\b20\d\d\b", "", rest))):
        raise ValueError(f"amount {text or 'missing'}")
    value = float(found[0].replace("$", "").replace(",", "")) if found else None
    return int(value) if value is not None and value.is_integer() else value, notes.get(rest, rest) or None


def disclosure(entry: dict) -> tuple[list[dict], dict, list[str]]:
    """The leases on one page, what the page says about them, and rows that could not be read."""
    tree = SOURCE.page(entry["page_url"])
    tables = [t for t in tree.find("table") if "member" in plain(words(t))[:20]]
    body = next((d for d in tree.find("div.body-text") if within(d, "table")), None)
    if not tables or body is None:
        raise ValueError("the disclosure page has no lease table")
    lines = [words(p) for p in within(body, "p") if words(p)]
    kinds = {m[1]: m[2].rstrip(" :.") for line in lines if (m := re.match(r"(\([a-z]\)) (.+)", line))}
    notes = {}
    for line in lines:
        if found := re.match(r"(\*|Note \d+)[:\s]*(.+)", line):
            notes[found[1]] = found[2]
    dated = {day(line) for line in lines if re.search(r"as at \d", line, re.I)}
    if dated != {entry["as_at"]}:
        raise ValueError(f"the page for {entry['as_at']} is dated {', '.join(map(str, dated)) or 'nothing'}")

    rows, skipped, found = [], [], False
    for table in tables:
        head, *body_rows = grid(table)
        if [plain(h) for h in head] == ["members name", "office address"]:
            why = next((line for line in lines if "yet to respond" in line), None)
            for row in body_rows:
                if not why or len(row) != 2 or not all(row):
                    skipped.append(f"{entry['as_at']} unverified separate listing: {' | '.join(row)[:80]}")
                    continue
                rows.append(dict(as_at=entry["as_at"], record="declaration not received", member=row[0],
                                 office_address=row[1], note=why, page_url=entry["page_url"]))
            continue
        if len(head) != 6 or not all(name in plain(h) for name, h in zip(COLUMNS, head)) \
                or not all("$ per month" in h for h in head[4:]):
            raise ValueError("the lease table's columns have changed: " + "; ".join(head))
        found = True
        for row in body_rows:
            try:
                member, address, related, kind, assessed, paid = row
                if not member or not address or related != "Yes":
                    raise ValueError("a blank or changed cell")
                assessment, assessment_note = money(assessed, notes)
                rent, rent_note = money(paid, notes)
                if kind not in kinds:
                    raise ValueError(f"relationship code {kind or 'missing'}")
            except ValueError as exc:
                skipped.append(f"{entry['as_at']} {' | '.join(row)[:80]}: {exc}")
                continue
            rows.append(dict(as_at=entry["as_at"], record="related-party lease", member=member, office_address=address,
                             landlord_related_party=related, relationship_code=kind, relationship_definition=kinds[kind],
                             market_assessment_per_month=assessment, market_assessment_note=assessment_note,
                             actual_paid_per_month=rent, actual_paid_note=rent_note, page_url=entry["page_url"]))
    if not found or not any(r["record"] == "related-party lease" for r in rows):
        raise ValueError("the lease table is missing or unreadable: " + "; ".join(skipped))
    published = " ".join(words(d) for d in tree.find("div.publish-date"))
    dates = {k: day(m[1]) if (m := re.search(label + r":\s*(\d+ \w+ \d{4})", published)) else None
             for k, label in (("published", "Originally published"), ("updated", "Last updated"))}
    pdf = next((a.get("href") for a in within(body, "a") if a.get("href").lower().endswith(".pdf")), None)
    return rows, dict(dates, purpose=lines[0], pdf_url=f"https://{HOST}{pdf}" if pdf and pdf.startswith("/") else pdf), skipped


def named(term: str, member: str) -> bool:
    """Each word asked for matches a word of the name. Parliament's own spelling varies between years:
    McLeod and MacLeod, Chris and Christopher."""
    def split(text):
        return [re.sub("^mac", "mc", word) for word in plain(text).split()]
    names = split(member)
    return all(any(name.startswith(word) or (name == "chris" and word == "christopher") for name in names) for word in split(term))


def find(args, field: str | None, term: str = ""):
    if field and not plain(term):
        raise Invalid(f"Give {'a name' if field == 'member' else 'an address, street, suburb or town'} to look for")
    index, skipped = disclosures()
    if getattr(args, "all", False):
        if args.as_at:
            raise Invalid("Use --as-at or --all, not both")
        chosen = index
    elif args.as_at:
        chosen = [d for d in index if d["as_at"] == args.as_at]
        if not chosen:
            if skipped:
                raise ValueError("cannot rule out the requested date: " + "; ".join(skipped))
            raise Invalid(f"No disclosure as at {args.as_at}. Published: {', '.join(d['as_at'] for d in index)}")
    else:
        if skipped:
            raise ValueError("the newest disclosure is uncertain: " + "; ".join(skipped))
        chosen = index[:1]
    results, about = [], {}
    for entry in chosen:
        rows, info, bad = disclosure(entry)
        about = about or info
        skipped += bad
        results += [r for r in rows if not field or (named if field == "member" else has)(term, r[field])]
    if skipped and not results:
        raise ValueError("no readable record matches, but some could not be read: " + "; ".join(skipped))
    info = dict(latest_data=chosen[0]["as_at"], source_url=chosen[0]["page_url"] if len(chosen) == 1 else URL,
                skipped=skipped, currency="NZD", rent_period="per month", scope=SCOPE, **about)
    if len(chosen) > 1:
        for key in ("published", "updated", "pdf_url"):  # these belong to one disclosure
            info.pop(key)
        info["disclosures_searched"] = [d["as_at"] for d in chosen]
    if field and not results:
        info["notice"] = (f"Nothing matches in the disclosures as at {', '.join(d['as_at'] for d in chosen)}. "
                          "That means no related-party lease was disclosed there, not that the member has no office.")
    return results, info


def years(args):
    index, skipped = disclosures()
    return index, dict(latest_data=index[0]["as_at"], skipped=skipped, scope=SCOPE)


def as_at(value: str) -> str:
    if not re.fullmatch(r"20\d\d-\d\d-\d\d", value):
        raise Invalid("--as-at is a disclosure date such as 2026-06-30. The years command lists them")
    return value


def show(row):
    if "record" not in row:
        print(row["as_at"], row["title"], "listed", row["listed_date"], row["page_url"])
        return
    print(f"{row['member']}, {row['office_address']} (as at {row['as_at']})")
    if row["record"] != "related-party lease":
        print("  " + row["note"])
        return
    print(f"  Related party {row['relationship_code']}: {row['relationship_definition']}")
    for field, label in (("market_assessment", "Independent market assessment"), ("actual_paid", "Actual paid")):
        amount, note = row[field + "_per_month"], row[field + "_note"]
        print(f"  {label}: " + ("no amount" if amount is None else f"${amount:,} a month") + (f" ({note})" if note else ""))


def build() -> Parser:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    every = sub.add_parser("list", help="every related-party lease in one disclosure")
    every.set_defaults(call=lambda args: find(args, None))
    one = sub.add_parser("member", help="disclosed leases for an MP")
    one.add_argument("name", help="surname, or first name and surname")
    one.set_defaults(call=lambda args: find(args, "member", args.name))
    place = sub.add_parser("office", help="disclosed leases by address, suburb or town")
    place.add_argument("text")
    place.set_defaults(call=lambda args: find(args, "office_address", args.text))
    for command in (every, one, place):
        command.add_argument("--as-at", type=as_at, metavar="YYYY-MM-DD", help="disclosure date, newest when omitted")
    for command in (one, place):
        command.add_argument("--all", action="store_true", help="search every published disclosure")
    index = sub.add_parser("years", help="the published disclosures")
    index.set_defaults(call=years)
    add_json(every, one, place, index)
    return parser


def lookup(argv):
    return SOURCE.run(argv, build())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    return emit(lookup(argv), "--json" in argv, show)


if __name__ == "__main__":
    raise SystemExit(main())
