#!/usr/bin/env python3
"""WorkSafe's restricted entry intervals (REIs) for pesticides, as set under regulation 13.23.

The full list is found on WorkSafe's page each time. Every answer carries source_url, publisher, licence and retrieved_at,
added in worksafe.py.
"""
from __future__ import annotations

import re
import time
from datetime import datetime
from typing import Any
from urllib.parse import urljoin

import pdf_pieces
import worksafe as ws

PAGE = "/topic-and-industry/hazardous-substances/regulations/restricted-entry-intervals-for-pesticides/"
LIST = re.compile(r"/dmsdocument/\d+-restricted-entry-intervals-for-pesticides-full-list/latest/")
HEADS = ("APPROVAL NUMBER", "SUBSTANCE NAME", "ACTIVE", "RESTRICTED ENTRY INTERVAL")
# 'Avocado 5 days', 'Pipfruit11 days', '68 days', 'Until dry', '24 hours after ventilation started', and 'Tomatoes 17' with no unit.
PERIOD = re.compile(r"(?P<crop>.*?)[\s,]*(?P<interval>\d+\s?(?:days?|hrs?|hours?)(?: (?:after|for) .+)?|until dry)", re.I)
NO_UNIT = re.compile(r"(?P<crop>\D+?) \d+")
GENERAL = re.compile(r"(?:all )?(?:other|outdoor|indoor) crops|all crops", re.I)
GUIDE = PAGE + "restricted-entry-intervals-for-pesticides-quick-guide/"
NOTE = ("An interval is how long people without the right protective equipment must stay out of the treated area. It applies where "
        "the pesticide is used according to its label, on crops named on the label. It is not a harvest or grazing withholding period.")
ABSENT = ("Many entries carry a description, not a brand name, because one approval covers several products. Take the HSR number "
          "from the product's label or safety data sheet and search for that. A set interval should also be on the label and safety data sheet.")


def row(cells: list[list[pdf_pieces.Piece]]) -> dict[str, Any]:
    """One approval. *cells* holds the pieces of its four columns, top to bottom."""
    number, name, active = (ws.tidy(" ".join(p.text for p in cell)) for cell in cells[:3])
    if not re.fullmatch(r"HSR\d{6}", number) or not name or not active:
        raise ValueError("no approval number, substance or active ingredient")
    lines: list[str] = []
    for piece in cells[3]:
        words = ws.tidy(piece.text)
        if words == "–":
            lines.append("")
        elif words and lines:
            lines[-1] = f"{lines[-1]} {words}".strip()
        elif words:
            raise ValueError("the interval column does not start with a dash")
    if not lines or not all(lines):
        raise ValueError("an interval is empty")
    intervals = []
    for line in lines:
        found, bare = PERIOD.fullmatch(line), NO_UNIT.fullmatch(line)
        item: dict[str, Any] = {"as_published": line, "crop": None, "interval": None}
        if found:
            item.update(crop=found["crop"].strip(" ,") or None, interval=found["interval"])
        elif bare:
            item.update(crop=bare["crop"].strip(" ,"), note="WorkSafe printed no unit on this line. Do not assume days or hours.")
        else:
            item["note"] = "This line has no plain number and unit. Quote it as it stands."
        intervals.append(item)
    # 'alpha-' at the end of a line and 'cypermethrin' on the next are one name.
    return {"approval_number": number, "substance": name, "active": re.sub(r"(\w-) (?=\w)", r"\1", active), "intervals": intervals}


def read_list(blob: bytes) -> tuple[str, list[dict], list[str]]:
    """Edition month, approvals and skipped rows of the full list."""
    found = pdf_pieces.pieces(blob)
    edition = next((p.text.strip() for p in found if re.fullmatch(r"[A-Z][a-z]+ \d{4}\s*", p.text)), "")
    month = datetime.strptime(edition, "%B %Y").strftime("%Y-%m")
    rows, skipped, seen = [], [], set()
    for page in range(1, found[-1].page + 1):
        held = [p for p in found if p.page == page and p.text.strip()]
        heads = [next((p for p in held if p.text.strip() == head), None) for head in HEADS]
        if not all(heads):
            raise ValueError(f"page {page} does not have the four expected columns")
        edges = [head.x - 3 for head in heads]
        body = [p for p in held if 40 < p.y < heads[0].y - 5 and p.x >= edges[0]]
        # Rows have an 18.75 pt gap, wrapped lines at most 11.4 pt. Keep a row
        # without an approval number from extending the previous approval.
        levels = sorted({p.y for p in body}, reverse=True)
        boundaries = {y for above, y in zip([heads[0].y, *levels], levels) if above - y > 15}
        starts = sorted(boundaries | {p.y for p in body if p.x < edges[1]}, reverse=True)
        stray = [p.text for p in body if not starts or p.y > starts[0] + 2]
        if stray:
            raise ValueError(f"page {page} has text above its first approval: {stray[0][:60]!r}")
        for top, bottom in zip(starts, [*starts[1:], 0]):
            cells: list[list] = [[], [], [], []]
            for piece in sorted((p for p in body if bottom + 2 < p.y <= top + 2), key=lambda p: (-p.y, p.x)):
                cells[sum(piece.x >= edge for edge in edges[1:])].append(piece)
            label = ws.tidy(" ".join(p.text for p in cells[0] + cells[1]))[:80]
            try:
                item = row(cells)
                if item["approval_number"] in seen:
                    raise ValueError("this approval is listed twice")
            except ValueError as exc:
                skipped.append(f"page {page}, {label}: {exc}")
                continue
            seen.add(item["approval_number"])
            rows.append({**item, "page": page})
    if len(rows) < 3 or len(skipped) > len(rows):
        raise ValueError("the list's rows cannot be read: " + "; ".join(skipped[:3]))
    return month, rows, skipped


def load() -> tuple[list[dict], dict[str, Any]]:
    markup = ws.fetch_page(ws.BASE + PAGE)
    page = ws.empty_page.read(markup)
    links = [a.get("href") for a in page.find("a.document") if LIST.fullmatch(a.get("href") or "")]
    if len(links) != 1:
        raise ValueError(f"the page has {len(links)} links to the full list")
    time.sleep(ws.PAUSE)
    url = urljoin(ws.BASE, links[0])
    month, rows, skipped = read_list(ws.fetch(url))
    current = []
    for link in page.find("a"):
        words = ws.text(link).replace("\n", " ")
        if (link.get("href") or "").endswith(".pdf") and re.search(r"REIs set|HSR\d{6}", words) and "superseded" not in words:
            current.append({"title": re.sub(r"\s*\[PDF.*", "", words), "url": urljoin(ws.BASE, link.get("href"))})
    meta = ws.base_meta(ws.BASE + PAGE, month)
    meta.update(list_url=url, list_edition=month, page_modified=ws.page_modified(markup), approvals_in_list=len(rows),
                guide_url=ws.BASE + GUIDE, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, note=NOTE)
    for item in rows:
        item["decision_documents"] = [d for d in current if item["approval_number"] in d["title"]]
    # An approval that has its own current decision document but is not in the list means that the list has fallen behind.
    listed = {item["approval_number"] for item in rows}
    behind = [d for d in current if (n := re.search(r"HSR\d{6}", d["title"])) and n[0] not in listed]
    if behind:
        meta["decisions_not_in_list"] = behind
    meta["general_decision_documents"] = [d for d in current if "HSR" not in d["title"]]
    return rows, meta


def crop_test(asked: str):
    """Matches a crop as whole words, one or many: 'pea' finds 'peas' but not 'pears', and 'stone fruit' finds 'Stonefruit'."""
    def pattern(word: str) -> str:
        if word.endswith(("berry", "berries")):
            return r"(?<![a-z0-9])" + re.sub(r"(?:y|ies)$", "", word) + r"(?:y|ies)(?![a-z0-9])"
        single = re.sub(r"(?<=o)es$|(?<=[a-z]{2})(?<!s)s$", "", word)
        return r"(?<![a-z0-9])" + r"\s?".join(single) + r"(?:e?s)?(?![a-z0-9])"

    words = ws.plain(asked).split()
    if not words:
        raise ws.InputError("type a crop after --crop")
    each, joined = [re.compile(pattern(word)) for word in words], re.compile(pattern("".join(words)))
    return lambda line: all(p.search(ws.plain(line)) for p in each) or bool(joined.search(ws.plain(line)))


def find(args) -> tuple[list, dict]:
    asked = ws.words(" ".join(args.text)) if args.text else []
    if not asked and args.crop is None and args.command == "find":
        raise ws.InputError("type an HSR number, a product name or an active ingredient, or use --crop")
    names_crop = crop_test(args.crop) if args.crop is not None else None
    rows, meta = load()
    found = [r for r in rows if ws.hits(asked, r["approval_number"], r["substance"], r["active"]) == len(asked)]
    if names_crop:
        kept: dict[str, list] = {"named": [], "general": [], "not named": []}
        for r in found:
            named = [i["as_published"] for i in r["intervals"] if names_crop(i["as_published"])]
            wide = [i["as_published"] for i in r["intervals"] 
                    if (i["interval"] and " for " not in i["interval"] if not i["crop"] else GENERAL.match(i["crop"]))]
            match = "named" if named else "general" if wide else "not named"
            kept[match].append({**r, "crop_match": match, "crop_lines": named or wide})
        meta["crop_matches"] = {match: len(held) for match, held in kept.items()}
        meta["crop_note"] = ("named: a line names the crop, perhaps as an exception. general: a line has no crop, or says 'other crops'. not named: neither, "
                             "but WorkSafe groups crops, such as 'Stonefruit', 'Citrus' or 'Vegetable brassicas', so check the lines.")
        # Without a product, the approvals that say nothing of the crop are only counted.
        found = kept["named"] + kept["general"] + (kept["not named"] if asked else [])
    shown = ws.limited(found, args.limit, meta)
    if not found:
        meta["no_match_note"] = ABSENT
    return shown, meta


def build() -> ws.Parser:
    parser = ws.Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, about in (("find", "intervals for one approval, product, active ingredient or crop"), ("list", "every approval in the list")):
        command = sub.add_parser(name, help=about)
        if name == "find":
            command.add_argument("text", nargs="*", help="HSR number, product name or active ingredient. All words must match")
            command.add_argument("--crop", help="show how each approval treats this crop, for example 'avocado'")
        else:
            command.set_defaults(text=[], crop=None)
        command.add_argument("--limit", type=ws.count, default=10, help="approvals to show, 0 for all (default 10)")
        command.add_argument("--json", action="store_true", help="machine-readable output")
        command.set_defaults(run=find)
    return parser


def main(argv: list[str] | None = None) -> int:
    return ws.main(build(), argv, ws.BASE + PAGE)


if __name__ == "__main__":
    raise SystemExit(main())
