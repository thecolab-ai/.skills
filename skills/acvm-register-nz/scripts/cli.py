#!/usr/bin/env python3
"""Look up registered animal medicines and farm chemicals, and quote their official labels."""
from __future__ import annotations

import html
import re
import urllib.parse
from collections import OrderedDict
from datetime import date, datetime, timedelta, timezone

from pdf_text import UNMAPPED, PdfError, read_pdf
from source import Answer, Parser, SkillError, fetch, positive, remember, run

REGISTER = "https://eatsafe.nzfsa.govt.nz/web/public/acvm-register"
HOSTS = ("eatsafe.nzfsa.govt.nz",)
PUBLISHER = "Ministry for Primary Industries"
LICENCE = (
    "CC BY 4.0 unless stated otherwise, third-party material excepted "
    "(terms: www.mpi.govt.nz/about-this-site/mpi-copyright). Label wording may belong to the registrant."
)
COLUMNS = ["Registration No", "Trade Name", "Product Type", "Registrant Name", "NZ Agent Name",
           "Condition ID", "Ingredient", "Content", "Unit"]
REGNO = re.compile(r"[A-Z]\d{6}")
STALE_DAYS = 7
MAX_LABELS = 6
GAP = "[GAP: text here may be covered or hidden on the label, so it is not quoted. Open the label.]"
COLUMN_GAP = "[GAP: covered or hidden text]"
TOPICS = {
    # Words a label uses for each topic. Lines are quoted, never interpreted.
    "withholding": r"with-?\s?h?olding|withdrawal (?:period|time)|\bw\.?h\.?ps?\b|pre-?harvest interval|\bPHI\b",
    "related": r"slaughter|\bdiscard(?:ed)?\b.*\b(?:milk|human)|\bmilk\b.*\bdiscard|do not graze|not be grazed|"
               r"grazing (?:restriction|interval)|(?:before|prior to|and|of) harvest|human consumption|not (?:be )?used? (?:in|on) .*food",
}


def text_of(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def stateless(url: str) -> str:
    """Drop the visitor's session from a link so it can be shared."""
    return re.sub(r";jsessionid=[^?#]*", "", html.unescape(url))


def published_name(name: str) -> str | None:
    """The name as the register prints it, or None when it is blank."""
    return " ".join(name.split()) or None


def iso(value: str, pattern: str) -> str:
    try:
        return datetime.strptime(value.strip(), pattern).date().isoformat()
    except ValueError as exc:
        raise SkillError(6, f"source format changed: unexpected date {value!r}") from exc


def nz_today() -> date:
    return (datetime.now(timezone.utc) + timedelta(hours=12)).date()


def parse_landing(page: str) -> dict:
    stamp = re.search(r"Updated\s+(\d{2})-(\d{2})-(\d{4})\s+at\s+(\d{2}:\d{2})", page)
    form = re.search(r'<form[^>]+action="([^"]+_action=search[^"]*)"', page)
    links = {text_of(label).lower(): stateless(url) for url, label in re.findall(
        r'<a\s+href="([^"]+_action=document[^"]+)"[^>]*>(.*?)</a>', page, re.S)}
    register, cancelled = links.get("entire register"), links.get("cancelled registrations in the last year")
    if not stamp or not form or not register or not cancelled:
        raise SkillError(6, "source format changed: the ACVM register page no longer has its update stamp, search form or downloads")
    day = f"{stamp[3]}-{stamp[2]}-{stamp[1]}"
    return {"updated": f"{day} {stamp[4]} NZ time", "updated_date": iso(day, "%Y-%m-%d"), "form": html.unescape(form[1]),
            "register": register, "cancelled": cancelled}


def landing() -> dict:
    return parse_landing(fetch(REGISTER, hosts=HOSTS, accept="text/html").body.decode("utf-8", "replace"))


def freshness(info: dict) -> tuple:
    age = (nz_today() - date.fromisoformat(info["updated_date"])).days
    if age > STALE_DAYS:
        return (f"STALE: the register was last updated {age} days ago, on {info['updated']}. Newer changes are missing.",)
    return ()


def parse_register(body: bytes, date_column: str) -> OrderedDict:
    """Group the flat file, which repeats a product for every type, condition and ingredient."""
    try:
        head, _, rest = body.decode("utf-8-sig").replace("\r\n", "\n").partition("\n")
    except UnicodeDecodeError as exc:
        raise SkillError(6, "source format changed: the register file is not UTF-8") from exc
    header, rest = head.split(","), rest.strip("\n")
    # Every value is quoted, but quotes and line breaks inside names are not escaped, so a CSV reader misreads them.
    if rest and not (len(rest) > 1 and rest[0] == rest[-1] == '"'):
        raise SkillError(6, "source format changed or download truncated: the register rows are not fully quoted")
    rows = [record.split('","') for record in rest[1:-1].split('"\n"')] if rest else []
    if header != [*COLUMNS, date_column]:
        raise SkillError(6, f"source format changed: unexpected register columns {header[:12]}")
    products: OrderedDict = OrderedDict()
    for number, row in enumerate(rows, 2):
        if len(row) != len(header):
            raise SkillError(6, f"source format changed: register row {number} has {len(row)} columns, expected {len(header)}")
        reg, name, kind, registrant, agent, condition, ingredient, content, unit, when = (" ".join(x.split()) for x in row)
        if not REGNO.fullmatch(reg) or not name:
            raise SkillError(6, f"source format changed: register row {number} has no valid registration number or name")
        item = products.setdefault(reg, {
            "registration_no": reg, "trade_name": name, "product_types": [], "active_ingredients": [],
            "registrant": published_name(registrant), "nz_agent": published_name(agent),
            "registration_date" if date_column.endswith("registration") else "cancellation_date": iso(when, "%d/%m/%Y") if when else None,
            "condition_ids": []})
        active = {"ingredient": ingredient or None, "content": content or None, "unit": unit or None}
        for key, value in (("product_types", kind), ("condition_ids", condition), ("active_ingredients", active if ingredient else None)):
            if value and value not in item[key]:
                item[key].append(value)
    return products


def download(url: str, column: str, info: dict) -> tuple:
    key = f"{url}#{info['updated']}"
    page = fetch(url, hosts=HOSTS, cache_key=key, timeout=90)
    products = parse_register(page.body, column)
    if column.endswith("registration") and len(products) < 1000:
        raise SkillError(6, f"the register file holds only {len(products)} products, so it looks incomplete")
    remember(key, page)
    return products, page.retrieved_at


def current() -> tuple:
    info = landing()
    products, retrieved = download(info["register"], "Date of registration", info)
    return info, products, retrieved


def listing(matches: list, args, info: dict, retrieved: str, notes: tuple = (), source: str | None = None) -> Answer:
    shown = matches[:args.limit]
    extra = {"total_matches": len(matches), "returned": len(shown), "complete": len(shown) == len(matches)}
    if not matches and not notes:
        notes += ("No match in this register. That does not show a product is unregistered: check the spelling, the cancelled list and the label's registration number.",)
    return Answer(shown, source or info["register"], retrieved, info["updated"], freshness(info) + notes, extra)


def check_type(value: str | None, products) -> str | None:
    if value is None:
        return None
    kinds = sorted({k for p in products for k in p["product_types"]})
    found = [k for k in kinds if k.lower() == value.lower()]
    if not found:
        raise SkillError(2, f"unknown product type {value!r}. Types in the register: {', '.join(kinds)}")
    return found[0]


def cmd_search(args) -> Answer:
    info, products, retrieved = current()
    kind = check_type(args.type, products.values())
    text = " ".join(args.text.lower().split())
    if not text:
        raise SkillError(2, "give some text to search for")
    matches = [p for p in products.values() if (kind is None or kind in p["product_types"])
               and (text in p["trade_name"].lower() or text == p["registration_no"].lower() or text in (p["registrant"] or "").lower())]
    return listing(matches, args, info, retrieved)


def cmd_ingredient(args) -> Answer:
    info, products, retrieved = current()
    kind = check_type(args.type, products.values())
    text = " ".join(args.name.lower().split())
    names = sorted({a["ingredient"] for p in products.values() for a in p["active_ingredients"] if text in a["ingredient"].lower()})
    if not text or not names:
        raise SkillError(2, f"no active ingredient in the register contains {args.name!r}. Check the spelling.")
    matches = [p for p in products.values() if (kind is None or kind in p["product_types"])
               and any(a["ingredient"] in names for a in p["active_ingredients"])]
    answer = listing(matches, args, info, retrieved)
    return answer._replace(extra={**answer.extra, "ingredient_names_matched": names})


def cmd_recent(args) -> Answer:
    info, products, retrieved = current()
    since = date.fromisoformat(info["updated_date"]) - timedelta(days=args.days)
    matches = sorted((p for p in products.values() if p["registration_date"] and p["registration_date"] >= since.isoformat()),
                     key=lambda p: p["registration_date"], reverse=True)
    answer = listing(matches, args, info, retrieved, ("These are first registration dates. Changes to existing registrations are not listed.",))
    return answer._replace(extra={**answer.extra, "registered_since": since.isoformat()})


def cmd_cancelled(args) -> Answer:
    info = landing()
    products, retrieved = download(info["cancelled"], "Date of cancellation", info)
    text = " ".join((args.text or "").lower().split())
    matches = [p for p in products.values() if text in p["trade_name"].lower() or text == p["registration_no"].lower()]
    notes = () if products else ("The ministry's file of cancellations in the last year has no entries at this update.",)
    return listing(matches, args, info, retrieved, notes, info["cancelled"])


def parse_details(page: str, reg: str) -> dict:
    fields = {text_of(k).lower(): text_of(v) for k, v in re.findall(
        r'<span class="itemLabel">(.*?)</span>\s*<span class="item">(.*?)</span>', page, re.S)}
    if "Registration details" not in page or fields.get("registration number") != reg or not fields.get("status") or not fields.get("trade name"):
        raise SkillError(6, f"source format changed: the details page for {reg} could not be read")
    panes = {text_of(name).lower(): body for name, body in re.findall(
        r'<div class="pane">\s*<h2>(.*?)</h2>(.*?)(?=<div class="pane">|<form)', page, re.S)}
    if not {"product types", "conditions", "active ingredients", "documents"} <= set(panes):
        raise SkillError(6, f"source format changed: the details page for {reg} is missing a section")
    table = [[text_of(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S)] for row in re.findall(r"<tr[^>]*>(.*?)</tr>", panes["active ingredients"], re.S)]
    if table and table[0] != ["Ingredient", "Content", "Unit"]:
        raise SkillError(6, f"source format changed: unexpected ingredient columns {table[0]}")
    labels, other = [], []
    groups = re.split(r'<span class="itemLabel">', panes["documents"])[1:]
    for group in groups:
        kind = text_of(group.split("</span>", 1)[0])
        for url, name in re.findall(r'<a\s+href="([^"]+_action=document[^"]+)"[^>]*>(.*?)</a>', group, re.S):
            (labels if kind.lower() == "labels" else other).append({"document": text_of(name), "url": stateless(url)})
    if len(re.findall(r"<a\s", panes["documents"])) != len(labels) + len(other):
        raise SkillError(6, f"source format changed: some documents listed for {reg} could not be read")
    registered = fields.get("registration date")
    return {
        "registration_no": reg, "trade_name": fields["trade name"], "status": fields["status"],
        "registrant": published_name(fields.get("registrant name", "")),
        "registration_date": iso(registered, "%d-%m-%Y") if registered else None,
        "product_types": [text_of(x) for x in re.findall(r'<div class="itemRow">(.*?)</div>', panes["product types"], re.S)],
        "active_ingredients": [dict(zip(("ingredient", "content", "unit"), (c or None for c in row))) for row in table[1:]],
        "conditions": [{"id": number, "text": text_of(body)} for number, body in re.findall(
            r"<b>\s*Condition\s+(\w+)\s*</b>:?(.*?)(?=<b>\s*Condition\s+\w+\s*</b>|$)", panes["conditions"], re.S)],
        "labels": labels, "decision_documents": other,
    }


def registration(value: str) -> str:
    match = re.fullmatch(r"([A-Za-z])0*(\d{1,6})", value.strip())
    if not match:
        raise SkillError(2, "the registration number must look like A006199 or P007250 (printed on the label as 'ACVM No.')")
    return f"{match[1].upper()}{int(match[2]):06d}"


def details(value: str) -> tuple:
    reg = registration(value)
    info = landing()
    fields = dict.fromkeys(("tradeName", "productType", "registrantName", "active", "startDateStr", "endDateStr"), "")
    body = urllib.parse.urlencode({**fields, "regNo": reg, "submit": "Search"}).encode()
    page = fetch(info["form"], hosts=HOSTS, data=body, accept="text/html", timeout=60)
    text = page.body.decode("utf-8", "replace")
    if "No Results Found" in text:
        raise SkillError(2, f"{reg} is not on the ACVM register as updated {info['updated']}. Check the number, then `cancelled {reg}`.")
    return info, parse_details(text, reg), page.retrieved_at


def cmd_product(args) -> Answer:
    info, item, retrieved = details(args.regno)
    return Answer([item], REGISTER, retrieved, info["updated"], freshness(info) + (
        f"Open {REGISTER} and search {item['registration_no']} to see this page. MPI has no direct link to a product.",
        "Withholding periods are only on the label: use the `label` command."))


def suspect(text: str) -> bool:
    """An unreadable character matters unless it is a bullet or a degree sign."""
    return UNMAPPED in re.sub(rf"(?<=\d)\s?{UNMAPPED}(?=\s?C\b)|^{UNMAPPED}(?=\s)", "", text)


def readable(row: dict) -> str:
    """The columns of a row whose every letter can be shown to be visible."""
    return " | ".join(text for text, why in row["cells"] if not why)


def with_gaps(row: dict) -> str:
    """The row as a reader sees it, with a gap in place of each column that may be hidden."""
    if not readable(row):
        return GAP
    return " | ".join(COLUMN_GAP if why else text for text, why in row["cells"])


def quote(pages: list, pattern: str, count: int) -> tuple:
    """Quote whole label rows around each match, in page order, with no interpretation.

    A passage with unreadable characters is refused. A row or column that a reader may not see on the label
    is replaced by GAP and its page is reported. If the match itself is hidden, the passage is refused.
    """
    passages, refused = [], []
    wanted = re.compile(pattern, re.I)
    for position, page in enumerate(pages):
        rows = page["rows"]
        hits = [i for i, r in enumerate(rows) if wanted.search(r["text"]) or any(map(wanted.search, r.get("layers", ())))]
        spans: list[list[int]] = []
        for hit in hits:
            # A second match inside a passage extends it, so its own rows are never cut off.
            if spans and hit < spans[-1][1]:
                spans[-1][1] = hit + count
            else:
                spans.append([hit, hit + count])
        for first, last in spans:
            row, size = rows[first], last - first
            chunk = [(page["page"], r) for r in rows[first:last]]
            following = [p for p in pages[position + 1:position + 2] if not p["unreadable"]]
            more = last < len(rows)
            if len(chunk) < size and following:
                more = len(following[0]["rows"]) > size - len(chunk)
                chunk += [(following[0]["page"], r) for r in following[0]["rows"][:size - len(chunk)]]
            if any(suspect(r["text"]) for _, r in chunk):
                refused.append((page["page"], "a matching passage has characters that could not be read"))
                continue
            refused += dict.fromkeys(
                (n, f"text in a matching passage may not be visible on the label ({r['hidden']}), so it is not quoted") for n, r in chunk if r["hidden"])
            if not wanted.search(readable(row)):
                again = next((h for h in hits if first < h < last and wanted.search(readable(rows[h]))), None)
                if again is not None:
                    spans.insert(spans.index([first, last]) + 1, [again, last])
                continue
            quoted, columns = [], False
            for _, r in chunk:
                if not readable(r):
                    if quoted[-1] != GAP:
                        quoted.append(GAP)
                    continue
                away = r["way"] != row["way"] or abs(r["x"] - row["x"]) > 8 * max(row["size"], 1)
                columns = columns or away or " | " in r["text"]
                quoted.append(("| " if away else "") + with_gaps(r))
            passages.append({"pages": sorted({n for n, _ in chunk}), "quote": quoted, "label_continues": more, "side_by_side_text": columns})
    return passages, refused


def read_label(document: dict, pattern: str, count: int) -> dict:
    page = fetch(document["url"], hosts=HOSTS, timeout=90)
    record = {"document": document["document"], "label_url": document["url"], "retrieved_at": page.retrieved_at,
              "result": "not found on the label", "reason": None, "passages": [], "pages": None, "pages_read": 0, "unreadable_pages": [], "pages_with_pictures": []}
    try:
        pages = read_pdf(page.body)
    except PdfError as exc:
        return {**record, "reason": f"the label text could not be read: {exc}"}
    record["pages"], record["pages_read"] = len(pages), sum(not p["unreadable"] for p in pages)
    record["unreadable_pages"] = [{"page": p["page"], "why": p["unreadable"]} for p in pages if p["unreadable"]]
    record["unreadable_pages"] += [{"page": p["page"], "why": "the page has lines, boxes or comments drawn over it, which may change or cross out text"} for p in pages if p["markup"]]
    record["pages_with_pictures"] = [p["page"] for p in pages if p["pictures"] and not p["unreadable"]]
    unseen = ""
    if record["pages_with_pictures"]:
        unseen = f"page(s) {', '.join(map(str, record['pages_with_pictures']))} also have pictures, which this tool cannot read and which may hold more label text"
    passages, refused = quote(pages, pattern, count)
    record["unreadable_pages"] += [{"page": number, "why": why} for number, why in refused]
    if passages:
        partial = bool(record["unreadable_pages"])
        return {**record, "result": "quoted from part of the label" if partial else "quoted from the label", "passages": passages,
                "reason": "; ".join(filter(None, ["some pages could not be fully read, so other periods may be missing or changed" if partial else "", unseen])) or None}
    if record["unreadable_pages"]:
        record["reason"] = "some or all of the label could not be read reliably"
    else:
        record["reason"] = "the readable text has no matching words; they may be in a picture or worded differently. Try --find related"
    if unseen:
        record["reason"] += f". Note that {unseen}"
    return record


def cmd_label(args) -> Answer:
    find = " ".join(args.find.split())
    if not find:
        raise SkillError(2, "--find needs some text")
    pattern = TOPICS.get(find.lower()) or re.escape(find).replace(r"\ ", r"\s+")
    info, item, retrieved = details(args.regno)
    notes = freshness(info) + (
        "Read the linked official label before acting. A quote can miss text in pictures, other pages or neighbouring columns.",
        "'Not found on the label' never means there is no withholding period.",
        "Periods differ by species, crop, use and dose. Off-label use is not covered by the label's period.")
    base = {k: item[k] for k in ("registration_no", "trade_name", "status")}
    documents = item["labels"][:MAX_LABELS]
    results = [{**base, **read_label(doc, pattern, args.lines)} for doc in documents]
    # A label counts as read when at least one of its pages could be.
    read = [r for r in results if r["pages_read"] or r["passages"]]
    if documents and not read:
        reasons = "; ".join(dict.fromkeys(r["unreadable_pages"][0]["why"] if r["unreadable_pages"] else r["reason"] for r in results))
        raise SkillError(6, f"none of the {len(documents)} label documents tried for {item['registration_no']} could be read ({reasons}). "
                            f"This does not mean there is no withholding period. Open {documents[0]['url']}")
    if not results:
        results = [{**base, "document": None, "label_url": None, "result": "not found on the label", "reason": "MPI lists no label document for this product", "passages": []}]
    if len(item["labels"]) > 1:
        notes += (f"MPI lists {len(item['labels'])} label documents. Check which one matches your pack.",)
    extra = {"labels_listed": len(item["labels"]), "labels_attempted": len(documents), "labels_read": len(read),
             "complete": bool(read) and len(read) == len(item["labels"]) and not any(r["unreadable_pages"] or r["pages_with_pictures"] for r in read), "searched_for": find}
    return Answer(results, documents[0]["url"] if documents else REGISTER, retrieved, info["updated"], notes, extra)


def build() -> Parser:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, handler, text: str) -> Parser:
        command = sub.add_parser(name, help=text, description=text)
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(run=handler)
        return command

    for name, handler, argument, text in (
            ("search", cmd_search, "text", "find registered products by trade name, registrant or registration number"),
            ("ingredient", cmd_ingredient, "name", "list registered products containing an active ingredient")):
        command = add(name, handler, text)
        command.add_argument(argument)
        command.add_argument("--type", help="product type, such as Herbicide or Endoparasiticide")
        command.add_argument("--limit", type=positive, default=25, help="most products to return (default 25)")
    command = add("product", cmd_product, "status, ingredients, conditions and documents for one registration number")
    command.add_argument("regno")
    command = add("label", cmd_label, "quote the approved label, by default its withholding period text")
    command.add_argument("regno")
    command.add_argument("--find", default="withholding", metavar="TEXT",
                         help="'withholding' (default), 'related' (slaughter, milk discard, grazing and harvest lines) or your own words")
    command.add_argument("--lines", type=positive, default=20, help="label rows to quote from each match (default 20)")
    command = add("recent", cmd_recent, "products first registered in the last N days")
    command.add_argument("--days", type=positive, default=30)
    command.add_argument("--limit", type=positive, default=50)
    command = add("cancelled", cmd_cancelled, "registrations cancelled in the last year")
    command.add_argument("text", nargs="?", help="optional trade name or registration number")
    command.add_argument("--limit", type=positive, default=50)
    return parser


def main(argv: list | None = None) -> int:
    return run(build(), REGISTER, PUBLISHER, LICENCE, argv)


if __name__ == "__main__":
    raise SystemExit(main())
