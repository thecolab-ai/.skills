#!/usr/bin/env python3
"""WorkSafe's register of electricity and gas Gazette notices, and its declared product definitions."""
from __future__ import annotations

import re
from typing import Any

import worksafe as ws

NOTICES = "/laws-and-regulations/electricity-and-gas-gazette-notices/"
ELECTRICAL = "/topic-and-industry/electricity/appliances-and-fittings/high-and-medium-risk-products/product-list/"
GAS = "/laws-and-regulations/regulations/gas-regulations/declared-articles/"
GAZETTE_LINK = "https://gazette.govt.nz/notice/id/"  # printed as a link, never fetched
GAZETTE = re.compile(r"https?://(?:www\.)?gazette\.govt\.nz/notice/id/(\d{4}-[a-z]{2}\d+)(?:[/?#].*)?", re.I)
NOTE = ("Notices as WorkSafe lists and classifies them, with its own short abstract. Corrections, withdrawals and replacement "
        "notices are separate entries. Read the linked Gazette notice for the exact product, dates and conditions. "
        "WorkSafe does not state here whether a notice is still in force.")
NO_MATCH = ("No listed notice names this in its title or abstract. That does not show the product is approved, safe or "
            "allowed: many notices describe a type of product instead of a model, and the abstract can be blank.")


def notice(article: ws.empty_page.Node) -> dict[str, Any]:
    rows = ws.labelled(article)
    title = ws.text(ws.one(ws.under(article, lambda n: n.tag == "h3"), "title"))
    link = ws.text(rows["Website"])
    found = GAZETTE.fullmatch(link)
    if not found:
        raise ValueError(f"unexpected Gazette link {link[:80]!r}")
    kind = ws.text(rows["Gazette type"])
    if not title or not kind:
        raise ValueError("no title or type")
    reference = found[1].lower()
    return {"id": reference, "notice_date": ws.day(rows["Notice date"]), "type": kind, "title": title.replace("\n", " "),
            "abstract": (ws.text(rows["Abstract"]) or None) if "Abstract" in rows else None, "gazette_reference": reference,
            "gazette_url": GAZETTE_LINK + reference}


def notices(args) -> tuple[list, dict]:
    asked = ws.words(" ".join(args.text)) if args.text else []
    register = ws.Register(NOTICES, "article.register-wrapper", notice).read()
    kind, year = register.choice("GazetteType", args.type), register.choice("NoticeYear", args.year)
    # The site's order is irregular, so sort by the notice's own date.
    held = sorted(register.rows, key=lambda r: (r["notice_date"], r["id"]), reverse=True)
    pool = [r for r in held if kind in (None, r["type"]) and (year is None or r["notice_date"].startswith(year))]
    scores = {r["id"]: ws.hits(asked, r["title"], r["abstract"]) for r in pool}
    rows = [r for r in pool if scores[r["id"]] == len(asked)]
    meta = ws.base_meta(ws.BASE + NOTICES, held[0]["notice_date"])
    shown = ws.limited(rows, args.limit, meta)
    meta.update(register.meta(), latest_data_meaning="date of the newest notice in the register", note=NOTE)
    if asked and not rows:
        meta["no_match_note"] = NO_MATCH
        near = sorted((r for r in pool if scores[r["id"]]), key=lambda r: -scores[r["id"]])
        meta["other_notices_with_some_of_the_words"] = [
            f"{r['notice_date']} {r['gazette_reference']} {r['title']}" for r in near[:10]]
    return [{k: v for k, v in r.items() if k != "id"} for r in shown], meta


def electrical(page: ws.empty_page.Page) -> tuple[list[dict], list[str]]:
    """Each product starts at an h3 'Declared article: X' under an accordion heading."""
    main = ws.one(page.find("#main-page-content"), "main content")
    rows: list[dict] = []
    skipped: list[str] = []
    for section in ws.under(main, lambda n: n.tag == "section" and "accordion" in n.classes()):
        group = ws.text(ws.one(ws.under(section, lambda n: n.tag == "h2"), "group heading"))
        products = ws.under(section, lambda n: n.tag == "h3")
        if not products:
            raise ValueError(f"no products under {group!r}")
        for head in products:
            title = ws.text(head).replace("\n", " ")
            after = head.parent.children[head.parent.children.index(head) + 1:]
            body = []
            for item in after:
                if isinstance(item, ws.empty_page.Node) and item.tag == "h3":
                    break
                if isinstance(item, ws.empty_page.Node):
                    body.append(ws.text(item))
            parts = re.split(r"^Definition:?$", "\n".join(b for b in body if b), flags=re.M)
            name = re.fullmatch(r"Declared article:\s*(.+)", title)
            if not name or len(parts) != 2 or not parts[1].strip():
                skipped.append(f"{title[:80]}: no single definition")
                continue
            rows.append({"product": name[1].strip(), "energy": "electricity", "group": group,
                         "examples": parts[0].strip() or None, "definition": parts[1].strip()})
    if not rows:
        raise ValueError("no declared electrical product could be read")
    return rows, skipped


def gas(page: ws.empty_page.Page, skipped: list[str]) -> list[dict]:
    main = ws.one(page.find("#main-page-content"), "main content")
    table = ws.one(ws.under(main, lambda n: n.tag == "table"), "declared article table")
    lines = [[ws.text(c) for c in tr.children if isinstance(c, ws.empty_page.Node)]
             for tr in ws.under(table, lambda n: n.tag == "tr")]
    if lines[0] != ["Product grouping", "Appliance or fitting", "Definition"] or len(lines) < 2:
        raise ValueError("unexpected gas product table")
    rows = []
    for line in lines[1:]:
        if len(line) != 3 or not all(line):
            skipped.append(f"Incomplete gas product: {' | '.join(line)}")
            continue
        group, name, definition = line
        rows.append({"product": name, "energy": "gas", "group": group, "examples": None, "definition": definition})
    if not rows:
        raise ValueError("no declared gas product could be read")
    return rows


def declared(args) -> tuple[list, dict]:
    asked = ws.words(" ".join(args.text)) if args.text else []
    rows, skipped, sources = [], [], {}
    for energy, path in (("electricity", ELECTRICAL), ("gas", GAS)):
        if args.energy not in (None, energy):
            continue
        markup = ws.fetch_page(ws.BASE + path)
        page = ws.empty_page.read(markup)
        if energy == "gas":
            found = gas(page, skipped)
        else:
            found, skipped = electrical(page)
            if not ws.under(page.root, lambda n: n.tag == "a" and "2016-au1471" in n.get("href")):
                raise ValueError("the product list no longer cites Gazette notice 2016-au1471")
        for row in found:
            row["source_url"] = ws.BASE + path
        rows += found
        sources[ws.BASE + path] = ws.page_modified(markup) or "not stated"
    matched = [r for r in rows if ws.hits(asked, r["product"], r["examples"], r["definition"]) == len(asked)]
    meta = ws.base_meta(next(iter(sources)), max(sources.values()) if "not stated" not in sources.values() else None)
    shown = ws.limited(matched, args.limit, meta)
    meta.update(
        partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, page_last_modified=sources,
        latest_data_meaning="when WorkSafe last changed the definition page", definitions_read=len(rows),
        note="Types of product that WorkSafe says need approval before sale. The electrical page reproduces Gazette notice "
             "2016-au1471 of 17 March 2016. Later declarations, such as electric vehicle adaptors, are in the notices "
             "command. This does not say whether any model is approved.")
    if asked and not matched:
        meta["no_match_note"] = "No definition uses all of these words. Another name may be used, so list them all with no words."
    return shown, meta


def build() -> ws.Parser:
    parser = ws.Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("notices", help="Gazette notices by brand, model, product, type or year, newest first")
    one.add_argument("text", nargs="*", help="words or a model number that must all be in the title or abstract")
    one.add_argument("--type", help="WorkSafe's notice type, for example 'Prohibition notice'")
    one.add_argument("--year", help="year of the notice")
    one.set_defaults(run=notices)
    two = sub.add_parser("declared", help="product types that need approval before sale, with their definitions")
    two.add_argument("text", nargs="*", help="words that must all be in the product, examples or definition")
    two.add_argument("--energy", choices=("electricity", "gas"))
    two.set_defaults(run=declared)
    for command in (one, two):
        command.add_argument("--limit", type=ws.count, default=20, help="entries to show, 0 for all (default 20)")
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return ws.main(build(), argv, ws.BASE + NOTICES)


if __name__ == "__main__":
    raise SystemExit(main())
