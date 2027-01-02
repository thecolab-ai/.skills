#!/usr/bin/env python3
"""WorkSafe's workplace exposure standards (WES) and biological exposure indices (BEI) by substance.

Every answer carries source_url, publisher, licence and retrieved_at, added in worksafe.py.
"""
from __future__ import annotations

import re
import time
from datetime import datetime
from typing import Any
from urllib.parse import urlencode, urljoin

import worksafe as ws

HOME = "/topic-and-industry/monitoring/workplace-exposure-standards-and-biological-exposure-indices/"
ALL = HOME + "all-substances/"
SEARCH = ALL + "SubstanceSearchForm/"
CAS = re.compile(r"\d{2,7}-\d\d-\d")
PAGES = 5  # The site's search is fuzzy and lists its best matches first.
UNIT = re.compile(r"ppm|mg|µg|μg|f/ml|fib|%|ppb", re.I)
NOTE = ("Guidance values, not prescribed exposure standards. WorkSafe says that they are for people trained in occupational health, "
        "and does not recommend that untrained people use them to assess risk. A value here does not say that a workplace is safe.")
KINDS = {"TWA": "wes_twa", "STEL": "wes_stel", "CEILING": "wes_ceiling"}


# -- lists of substances ----------------------------------------------------------------------------

def listing(node: ws.empty_page.Node) -> dict[str, Any]:
    link = ws.one(ws.under(node, lambda n: n.tag == "a"), "substance link")
    path = (link.get("href") or "").split("?")[0]
    if not re.fullmatch(re.escape(ALL) + r"view/[^/]+/", path):
        raise ValueError("a substance link leads somewhere unexpected")
    rest = ws.text(node).replace("\n", " ")[len(ws.text(link).replace("\n", " ")):]
    found = re.fullmatch(r"\s*(?:Alternative names: (.*?))?\s*CAS numbers:(.*)", rest)
    if not found:
        raise ValueError(f"the entry for {ws.text(link)[:60]} has a new layout")
    return {"substance": ws.text(link).replace("\n", " "), "alternative_names": re.sub(r"\s+([,;])", r"\1", found[1] or "") or None,
                 "cas_numbers": CAS.findall(found[2]), "url": urljoin(ws.BASE, path)}


def listed(page: ws.empty_page.Page, skipped: list[str]) -> list[dict[str, Any]]:
    rows = []
    entries = page.find("div.substance-result")
    for node in entries:
        try:
            rows.append(listing(node))
        except ValueError as exc:
            skipped.append(f"{ws.text(node)[:60]}: {exc}")
    if entries and not rows:
        raise ValueError("no substance listing could be read")
    return rows


def search(asked: str, skipped: list[str]) -> tuple[list[dict], list[dict], bool]:
    """Substances that really match, the site's nearest others, and whether matches may be left on pages not read."""
    cas = asked.strip() if CAS.fullmatch(asked.strip()) else None
    wanted = [] if cas else ws.words(asked)
    if re.fullmatch(r"\s*\d{5,10}\s*", asked):
        raise ws.InputError("a CAS number needs its hyphens, for example 67-64-1")
    matches, others, seen = [], [], set()
    for number in range(PAGES):
        query = {"q": asked, "action_doSearch": "Search", **({"start": str(number * ws.PAGE_SIZE)} if number else {})}
        markup = ws.fetch_page(ws.BASE + SEARCH + "?" + urlencode(query))
        page = ws.empty_page.read(markup)
        if (asked, True) not in [(ws.tidy(value), shown) for value, shown in page.field("q")]:
            raise ValueError("the page answers a different search")
        summary = ws.text(ws.one(page.find("p.result-summary"), "result count"))
        rows = listed(page, skipped)
        if summary == "No results found." and not rows and not number:
            return [], [], False
        if not re.fullmatch(r"Found [\d,]+ result\(s\)", summary) or not rows:
            raise ValueError(f"unexpected search page: {summary[:60]}")
        good = 0
        for row in rows:
            fits = cas in row["cas_numbers"] if cas else ws.hits(wanted, row["substance"], row["alternative_names"]) == len(wanted)
            good += fits
            if row["url"] not in seen:
                seen.add(row["url"])
                (matches if fits else others).append(row)
        if not page.find("button.js-show_more_ajax"):
            break
        if not good:
            return matches, others, True
        time.sleep(ws.PAUSE)
    else:
        return matches, others, True
    return matches, others, False


def exactness(asked: str, row: dict) -> int:
    """An exact name comes first, then an exact other name, then a name that starts this way, then the site's own order."""
    names = [ws.plain(name) for name in re.split(r"[,;] ", row["alternative_names"] or "")]
    name, typed = ws.plain(row["substance"]), ws.plain(asked)
    return 0 if name == typed else 1 if typed in names else 2 if (name + " ").startswith(typed + " ") else 3


# -- one substance ------------------------------------------------------------------------------------

def pairs(node: ws.empty_page.Node) -> dict[str, list[str]]:
    """Each label of a <dl> with its values. WorkSafe prints '-' where it publishes nothing."""
    found: dict[str, list[str]] = {}
    label = None
    for item in ws.under(node, lambda n: n.tag in ("dt", "dd")):
        words = ws.text(item)
        if item.tag == "dt":
            label = words
            if label in found:
                raise ValueError(f"{label} is given twice")
            found[label] = []
        elif label is None:
            raise ValueError("a value has no label")
        elif words:
            found[label].append(words)
    return found


def only(values: list[str]) -> str | None:
    return "\n".join(values) or None


def substance(markup: str, expected: dict | None = None) -> dict[str, Any]:
    page = ws.empty_page.read(markup)
    section = ws.one(page.find("section.page-substance-view"), "substance")
    heads = [ws.text(h).replace("\n", " ") for h in page.find("h1") if ws.text(h) != "Search"]
    # Values sit under the nearest heading before them.
    blocks: dict[str, list[ws.empty_page.Node]] = {}
    notations, heading, after = None, None, False
    for node in section.walk():
        if node.tag == "h2":
            heading = ws.text(node)
            blocks.setdefault(heading, [])
        elif node.tag == "dl" and heading:
            blocks[heading].append(node)
        elif node.tag == "h3" and ws.text(node) == "Notations":
            holder = node.parent.parent
            notations = [line for line in ws.text(holder).split("\n") if line not in ("Notations", "-")]
            for box in ws.under(holder, lambda n: n.tag == "dl"):
                inside = set(ws.text(box).split("\n"))
                notations = [line for line in notations if line not in inside]
    wes, bei = blocks.get("Workplace exposure standards"), blocks.get("Biological exposure index", [])
    if len(heads) != 1 or not wes or len(wes) != 2 or notations is None:
        raise ValueError("the substance page has a new layout")
    if expected:
        identity = ws.text(section).split("Workplace exposure standards", 1)[0]
        if heads[0] != expected["substance"] or set(CAS.findall(identity)) != set(expected["cas_numbers"]):
            raise ValueError("the substance name or CAS numbers disagree with the listing")
    values, about = pairs(wes[0]), pairs(wes[1])
    if set(values) != set(KINDS) or set(about) != {"Notes", "Year adopted", "Next review"}:
        raise ValueError("the exposure standard has new labels")
    entry: dict[str, Any] = {"substance": heads[0], **{name: values[label] for label, name in KINDS.items()},
                             "notations": notations, "notes": only(about["Notes"]), "year_adopted": only(about["Year adopted"]),
                             "next_review": only(about["Next review"]), "biological_exposure_indices": []}
    extra = {}
    for box in bei:
        held = pairs(box)
        if set(held) == {"Determinant", "Sampling Time", "BEI"}:
            entry["biological_exposure_indices"].append({"determinant": only(held["Determinant"]),
                                                         "sampling_time": only(held["Sampling Time"]), "bei": only(held["BEI"])})
        elif set(held) == {"Notes", "Year adopted"}:
            extra = {"bei_notes": only(held["Notes"]), "bei_year_adopted": only(held["Year adopted"])}
        else:
            raise ValueError("the biological exposure index has new labels")
    entry.update(extra)
    shown = [value for label in values for value in values[label]]
    remarks = []
    if not shown:
        remarks.append("WorkSafe's page gives no TWA, STEL or ceiling for this substance. That does not mean that it is harmless.")
    if any(not UNIT.search(value) for value in shown):
        remarks.append("A value here has no unit on WorkSafe's page. Check it in the edition PDF. (r) marks respirable dust.")
    if remarks:
        entry["remarks"] = remarks
    return entry


# -- commands ---------------------------------------------------------------------------------------------

def edition() -> dict[str, Any]:
    """Which edition is in force. The substance pages do not say, and their own dates are years old."""
    markup = ws.fetch_page(ws.BASE + HOME)
    words = " ".join(ws.text(node).replace("\n", " ") for node in ws.empty_page.read(markup).find("section#main-page-content"))
    found = re.search(r"the (\d+)\w\w edition of the book, effective from ([A-Z][a-z]+ \d{4})", words)
    if not found:
        raise ValueError("the page no longer names the edition in force")
    links = [a.get("href") for a in ws.empty_page.read(markup).find("a.document") if f"-{found[1]}th-edition" in (a.get("href") or "")]
    return {"edition": int(found[1]), "effective_from": datetime.strptime(found[2], "%B %Y").strftime("%Y-%m"),
            "edition_pdf": urljoin(ws.BASE, links[0]) if links else None, "page_modified": ws.page_modified(markup)}


def start(url: str) -> dict[str, Any]:
    now = edition()
    meta = ws.base_meta(url, now["effective_from"])
    meta.update(now, partial=False, skipped_count=0, skipped=[])
    time.sleep(ws.PAUSE)
    return meta


def find(args) -> tuple[list, dict]:
    asked = ws.tidy(" ".join(args.text))
    ws.words(asked)
    meta = start(ws.BASE + SEARCH + "?" + urlencode({"q": asked, "action_doSearch": "Search"}))
    matches, others, more = search(asked, meta["skipped"])
    matches.sort(key=lambda row: exactness(asked, row))
    chosen = ws.limited(matches, args.limit, meta)
    results = []
    for row in chosen:
        time.sleep(ws.PAUSE)
        try:
            results.append({**row, **substance(ws.fetch_page(row["url"]), row)})
        except (ValueError, ws.nzfetch.UnexpectedReply) as exc:
            if isinstance(exc, (ws.nzfetch.Blocked, ws.nzfetch.RateLimited)):
                raise
            meta["skipped"].append(f"{row['substance']}: {exc}")
    if chosen and not results:
        raise ValueError("no substance page could be read: " + "; ".join(meta["skipped"][:2]))
    meta.update(returned=len(results), partial=bool(meta["skipped"]), skipped_count=len(meta["skipped"]), note=NOTE)
    if len(matches) > len(chosen):
        meta["other_matches"] = [row["substance"] for row in matches[len(chosen):]][:40]
    if more:
        meta["search_note"] = "WorkSafe has more pages. Reading stopped after a page without matches or at the five-page limit. The count may be low."
    if not matches:
        meta["no_match_note"] = ("No substance matched on the pages read. That does not mean that there is no hazard. Try the CAS number, another "
                                 "chemical name or the New Zealand spelling (sulphur, aluminium).")
        meta["nearest_names"] = [row["substance"] for row in others[:5]]
    return results, meta


def names(args) -> tuple[list, dict]:
    if not re.fullmatch(r"[a-zA-Z]", args.letter):
        raise ws.InputError("give one letter, for example: names w")
    url = f"{ws.BASE}{ALL}browse/{args.letter.lower()}/"
    meta = start(url)
    page = ws.empty_page.read(ws.fetch_page(url))
    active = [ws.text(a) for a in page.find("a.alphabet-navigation__link--active")]
    if active != [args.letter.upper()] or page.find("button.js-show_more_ajax"):
        raise ValueError("the page does not show the whole list for that letter")
    rows = listed(page, meta["skipped"])
    meta.update(partial=bool(meta["skipped"]), skipped_count=len(meta["skipped"]))
    shown = ws.limited(rows, args.limit, meta)
    if not rows:
        meta["no_match_note"] = f"WorkSafe lists no substance under {args.letter.upper()}. Names can start with a number, so try find."
    return shown, meta


def build() -> ws.Parser:
    parser = ws.Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, run, about, limit in (("find", find, "exposure standards and indices for a substance", 3),
                                    ("names", names, "names of the substances under one letter", 0)):
        command = sub.add_parser(name, help=about)
        if name == "find":
            command.add_argument("text", nargs="+", help="name, other name or CAS number, for example 'acetone' or 67-64-1")
        else:
            command.add_argument("letter", help="one letter")
        command.add_argument("--limit", type=ws.count, default=limit, help=f"substances to show, 0 for all (default {limit or 'all'})")
        command.add_argument("--json", action="store_true", help="machine-readable output")
        command.set_defaults(run=run)
    return parser


def main(argv: list[str] | None = None) -> int:
    return ws.main(build(), argv, ws.BASE + HOME)


if __name__ == "__main__":
    raise SystemExit(main())
