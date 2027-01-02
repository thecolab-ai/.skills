#!/usr/bin/env python3
"""TAIC's aviation safety recommendations: who was told to do what, when and why."""
from __future__ import annotations

import html
import re
from urllib.parse import urlencode

import runner
import taic
from runner import InputError, Parser, fold, iso_day, nzfetch, settle

MODE = "aviation"
SCOPE = ("Recommendations issued. The register does not say whether they were accepted or carried out.")
LONG = 300  # the list stops at the last full sentence within 600 characters, so only short wording is surely whole
UNLISTED = {430: "FAA"}  # used on six recommendations but missing from the site's own list of recipients
ALSO_KNOWN = {"civil aviation authority": "CAA", "director of civil aviation": "CAA", "caa nz": "CAA", "air new zealand": "Air NZ",
              "ministry of transport": "MoT", "easa": "European Union Aviation Safety Agency", "airways new zealand": "Airways",
              "maritime nz": "MNZ", "maritime new zealand": "MNZ", "federal aviation administration": "FAA",
              "new zealand defence force": "NZ Defence Force", "nzdf": "NZ Defence Force", "doc": "Department of Conservation"}


def recipients(src) -> dict[int, str]:
    """Names behind the register's recipient numbers, from the search form."""
    page = src.text(taic.REGISTER + "?type=recommendation")
    form = re.search(r'<select[^>]*name="field_recipient_name".*?</select>', page, re.S)
    names = {int(n): " ".join(html.unescape(t).split()) for n, t in re.findall(r'<option value="(\d+)"[^>]*>([^<]*)', form[0] if form else "")}
    if not names:
        raise ValueError("the register's list of recipients is missing")
    return {**UNLISTED, **names}


def choose(names: dict[int, str], asked: str) -> dict[int, str]:
    """Every recipient whose name holds the words asked for, so CAA also finds joint entries such as MOT & CAA."""
    wanted = fold(ALSO_KNOWN.get(fold(asked), asked))
    if not wanted:
        raise InputError("--recipient is empty")
    found = {n: name for n, name in names.items() if re.search(rf"\b{re.escape(wanted)}\b", fold(name))}
    if not found:
        near = sorted(name for name in names.values() if wanted.split()[0] in fold(name))[:8]
        raise InputError(f"TAIC's register has no recipient {asked!r}" + (f". Similar: {', '.join(near)}" if near else ""))
    if len(found) > 6:
        raise InputError(f"{asked!r} matches {len(found)} recipients. Be more exact: {', '.join(sorted(found.values())[:20])}")
    return found


def read(record: dict, names: dict[int, str]) -> dict:
    alias, who = taic.value(record, "path", "alias"), taic.value(record, "field_recipient_name", "target_id")
    if not re.fullmatch(r"/recommendation/[\w-]+", alias):
        raise ValueError(f"unexpected address {alias}")
    if taic.value(record, "field_mode", "target_id") != taic.MODES[MODE]:
        raise ValueError("it is not an aviation record")
    related = [entry.get("url") for entry in record.get("field_related_investigations") or []]
    result = {"number": taic.value(record, "title").strip(), "recipient": names.get(who, f"unnamed recipient {who}"),
              "issued": taic.day(taic.value(record, "field_published_date")),
              "summary": taic.plain(taic.value(record, "field_summary") or ""),
              "inquiries": [{"number": u.rsplit("/", 1)[-1].upper(), "url": taic.ROOT + u} for u in related if u],
              "url": taic.ROOT + alias}
    if not result["number"] or not result["issued"] or not result["summary"]:
        raise ValueError("number, issue date or wording is missing")
    return result


def label(record) -> str:
    try:
        return taic.value(record, "title").strip()
    except (KeyError, IndexError, TypeError, AttributeError):
        return "a record with no number"


def listing(args, src) -> tuple[list[dict], dict]:
    words = fold(" ".join(args.words)).split()
    if args.words and not words:
        raise InputError("the search words are empty")
    low, high = (iso_day(d).isoformat() if d else None for d in (args.from_, args.to))
    if low and high and low > high:
        raise InputError(f"{low} is after {high}")
    names = recipients(src)
    chosen = choose(names, args.recipient) if args.recipient is not None else {None: None}
    base = {"sort_by": "latest", **({"search_api_fulltext": " ".join(args.words)} if words else {})}

    found, skipped, elsewhere = {}, [], 0
    for who in chosen:
        kept = 0
        # The register silently returns no rows for IDs missing from its form.
        query = {**base, "field_recipient_name": who} if who and who not in UNLISTED else base
        for record in taic.register(src, "recommendation", [MODE], query):
            try:
                row = read(record, names)
                if who is not None and taic.value(record, "field_recipient_name", "target_id") != who:
                    if who in UNLISTED:
                        continue
                    raise ValueError(f"unexpected recipient {row['recipient']}")
            except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
                skipped.append(f"{label(record)}: {exc!r}")
                continue
            if low and row["issued"] < low:
                break  # newest first
            if (high and row["issued"] > high) or row["url"] in found:
                continue
            if words and not all(re.search(rf"\b{re.escape(w)}", fold(row["summary"])) for w in words):
                elsewhere += 1
                continue
            found[row["url"]] = row
            kept += 1
            if kept > args.limit:
                break
    ordered = sorted(found.values(), key=lambda r: r["issued"], reverse=True)
    rows, more = ordered[:args.limit], len(ordered) > args.limit
    warnings = []
    if more:
        warnings.append(f"More recommendations match than the {args.limit} shown. Raise --limit or narrow the dates.")
    if elsewhere:
        warnings.append(f"{elsewhere} other record{'s' if elsewhere > 1 else ''} matched TAIC's own search but not in the summary wording, and "
                        f"{'are' if elsewhere > 1 else 'is'} not listed.")
    if words:
        warnings.append(taic.WHOLE_WORDS)
    long = [r["number"] for r in rows if len(r["summary"]) >= LONG]
    if long:
        warnings.append(f"TAIC's list drops the end of long wording without saying so. Read the full text before quoting: {', '.join(long)}")
    query = {f"field_mode[{taic.MODES[MODE]}]": taic.MODES[MODE], "type": "recommendation", **base}
    if args.recipient and len(chosen) == 1 and next(iter(chosen)) not in UNLISTED:
        query["field_recipient_name"] = next(iter(chosen))
    meta = src.meta(f"{taic.REGISTER}?{urlencode(query)}", latest_data=max((r["issued"] for r in rows), default=None), feed_url=taic.FEED)
    return rows, {**meta, **settle(rows, skipped), "more_available": more, "matched_elsewhere": elsewhere,
                  "recipients_matched": sorted(chosen.values()) if args.recipient else None, "scope": SCOPE, "warnings": warnings}


def detail(args, src) -> tuple[list[dict], dict]:
    typed = args.number.strip().lower()
    asked, unnumbered = re.fullmatch(r"(\d{3}[ab]?)\s*/?\s*(\d{2})", typed), re.fullmatch(r"no[ -]id(\d+)", typed)
    if unnumbered:  # one 1990 record never had a number
        number, slug = f"no ID{unnumbered[1]}", f"no-id{unnumbered[1]}"
    elif asked:
        number, slug = f"{asked[1]}/{asked[2]}", asked[1] + asked[2]
    else:
        raise InputError(f"{args.number!r} is not a recommendation number: use the form 029/26, with its leading zero")
    url = f"{taic.ROOT}/recommendation/{slug}"
    try:
        page = src.text(url)
    except nzfetch.UnexpectedReply as exc:
        if exc.status == 404:
            raise InputError(f"TAIC has no recommendation {number}") from None
        raise
    head = re.search(r'<header class="screen-head" data-mode="(\w+)" data-type="recommendation".*?</header>(.*?)</main>', page, re.S)
    if not head:
        raise ValueError("the recommendation page is incomplete or has changed")
    if head[1] != MODE:
        raise InputError(f"{number} is a {head[1]} recommendation, not an aviation one")
    items = dict((taic.plain(k), v) for k, v in re.findall(r'<dt class="metadata__label">(.*?)</dt>\s*<dd class="metadata__value">(.*?)</dd>', head[0], re.S))
    issued = re.search(r'<time datetime="(\d{4}-\d\d-\d\d)T', items["Issue date"])
    wording = "\n".join(filter(None, (taic.plain(b) for b in re.findall(r'field--name-field-rich-content.*?<div class="field__item">(.*?)</div>', head[2], re.S))))
    shown = re.search(r'heading--english"[^>]*>(.*?)</h1>', head[0], re.S)
    if not shown or taic.plain(shown[1]) != number or not issued or not wording:
        raise ValueError("the number, issue date or wording could not be read")
    row = {"number": number, "recipient": taic.plain(items["Recipient"]), "issued": taic.day(issued[1]), "wording": wording,
           "inquiries": [{"number": u.rsplit("/", 1)[-1].upper(), "title": taic.plain(t), "url": taic.ROOT + u}
                         for u, t in re.findall(r'<a href="(/inquiry/[^"]+)"[^>]*>(.*?)</a>', items.get("Related inquiries", ""), re.S)],
           "url": url}
    return [row], {**src.meta(url, latest_data=row["issued"]), "count": 1, "partial": False, "scope": SCOPE, "warnings": []}


def answer(args, src):
    return (listing if args.command == "list" else detail)(args, src)


def show(args, rows, meta) -> None:
    if not rows:
        print("No matching recommendations.")
    for row in rows:
        print(f"{row['number']}  to {row['recipient']}, issued {row['issued']}\n  {row.get('wording') or row['summary']}")
        for inquiry in row["inquiries"]:
            print(f"  From inquiry {inquiry['number']}{': ' + inquiry['title'] if inquiry.get('title') else ''}  {inquiry['url']}")
        print(f"  {row['url']}")
    print(f"Note: {SCOPE}")


def build() -> Parser:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("list", help="recommendations, newest first")
    find.add_argument("words", nargs="*", help="words that must all appear in the summary wording")
    find.add_argument("--recipient", metavar="NAME", help="who it was addressed to, for example CAA or Airbus")
    find.add_argument("--from", dest="from_", metavar="YYYY-MM-DD", help="issued on or after")
    find.add_argument("--to", metavar="YYYY-MM-DD", help="issued on or before")
    find.add_argument("--limit", type=taic.limit, default=10)
    one = sub.add_parser("recommendation", help="full wording of one recommendation")
    one.add_argument("number", help="for example 029/26")
    for command in (find, one):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return runner.run(build(), taic.source(taic.REGISTER), answer, show, argv)


if __name__ == "__main__":
    raise SystemExit(main())
