#!/usr/bin/env python3
"""Look up an online casino on the list published by New Zealand's Department of Internal Affairs."""
from __future__ import annotations

import re
from urllib.parse import urlsplit

import common
from common import InputError, Parser, SourceError, inner, matches, plain, words

PLAYERS = "https://www.dia.govt.nz/Online-Gambling-for-players"
PROVIDERS = "https://www.dia.govt.nz/Online-Gambling-for-Providers"
PUBLISHER = "Department of Internal Affairs"
LICENCE = "CC BY 4.0 unless otherwise stated"
SOURCE = common.Source(PLAYERS, ("www.dia.govt.nz",))
HEADINGS = ("h1", "h2", "h3", "h4")


def sections(page) -> dict[str, dict]:
    """The text, lists and tables under each heading of the page's main part."""
    body = next(iter(page.find("#bd")), None)
    if body is None:
        raise SourceError("the page has no main part")
    out: dict[str, dict] = {}
    current = None
    for node in body.walk():
        if node.tag in HEADINGS and words(node):
            current = out.setdefault(plain(words(node)), {"heading": words(node), "text": [], "items": [], "flow": [], "tables": []})
        elif current is None:
            continue
        elif node.tag == "table":
            current["tables"].append(node)
        elif node.tag in ("p", "li") and not node.inside("table") and not node.parent.inside("p", "li") and words(node):
            current["items" if node.tag == "li" else "text"].append(words(node))
            current["flow"].append(words(node))
    return out


def updated(parts: dict[str, dict]) -> tuple[str | None, str | None]:
    """The page's own "Updated December 2026" as printed, and as YYYY-MM or YYYY-MM-DD."""
    for part in parts.values():
        for text in part["text"]:
            found = re.fullmatch(r"Updated:? (.+)", text)
            if found:
                day = common.written_day(found[1])
                month = re.fullmatch(r"([A-Za-z]+) (\d{4})", found[1])
                number = common.month_number(month[1]) if month else None
                return found[1], day.isoformat() if day else f"{month[2]}-{number:02d}" if number else None
    return None, None


def host(text: str) -> str | None:
    """A web address or bare domain as a plain host name, or None when the text is a name."""
    text = text.strip().casefold()
    if " " in text or not re.search(r"\w\.\w", text):
        return None
    name = urlsplit(text if "://" in text else "//" + text).hostname or ""
    return name.removeprefix("www.").rstrip(".") or None


def casinos(page) -> tuple[list[dict], dict, list[dict]]:
    parts = sections(page)
    staying = next((part for name, part in parts.items() if name.startswith("online casinos staying in")), None)
    unlicensed = next((part for name, part in parts.items() if name.startswith("casinos are not yet licensed")), None)
    if (not staying or len(staying["tables"]) != 1 or not unlicensed
            or not any("have not yet been granted a licence" in plain(line) for line in unlicensed["flow"])):
        raise SourceError("DIA's list of online casinos staying while their applications are reviewed is gone or has a new meaning. "
                          "Licences or a public register may have been published. Read the page itself")
    rows = common.table_rows(staying["tables"][0])
    headings = [plain(words(cell)) for cell in rows[0]] if rows else []
    if len(headings) != 3 or headings[:2] != ["online casino name", "link to website"] or "app store" not in headings[2]:
        raise SourceError("the list of online casinos has other columns than expected")
    records, skipped = [], []
    for number, cells in enumerate(rows[1:], 1):
        texts = [words(cell) for cell in cells]
        if not any(texts):
            continue
        try:
            sites = [host(anchor.get("href")) for anchor in inner(cells[1], "a")] if len(cells) in (2, 3) else []
        except ValueError:
            sites = []
        sites = list(dict.fromkeys(site for site in sites if site))
        if not texts[0] or not sites:
            skipped.append({"row": number, "text": " | ".join(texts)[:120], "reason": "no name or no website"})
            continue
        apps = inner(cells[2], "a") if len(cells) == 3 else []
        records.append({"name": texts[0], "website_host": sites[0], "other_hosts": sites[1:], "app_stores": [words(anchor) for anchor in apps if words(anchor)], "app_text": (texts[2] or None) if len(cells) == 3 else None,
                        "list": staying["heading"]})
    if not records:
        raise SourceError("the list of online casinos has no readable rows")
    others = next((part for name, part in parts.items() if name.startswith("all other online casinos")), None)
    status = {"list_heading": staying["heading"], "list_meaning": staying["text"], "licence_heading": unlicensed["heading"],
              "licence_text": unlicensed["flow"],
              "other_casinos_heading": others["heading"] if others else None, "other_casinos": others["flow"] if others else []}
    return records, status, skipped


def timeline(parts: dict[str, dict]) -> list[dict]:
    for part in parts.values():
        for table in part["tables"]:
            rows = [[words(cell) for cell in cells] for cells in common.table_rows(table)]
            if rows and [plain(text) for text in rows[0]] == ["when", "activity", "description"]:
                if any(any(row) and (len(row) != 3 or not row[1]) for row in rows[1:]):
                    raise SourceError("an activity on the licensing timeline could not be read")
                found = [{"when": row[0], "activity": row[1], "description": row[2]} for row in rows[1:] if len(row) == 3 and row[1]]
                if found:
                    return found
    raise SourceError("the licensing timeline was not found")


def companies(parts: dict[str, dict]) -> tuple[list[dict], str | None]:
    part = parts.get("successful auction participants")
    if not part or not part["items"]:
        raise SourceError("the list of successful auction participants was not found")
    out = []
    for text in part["items"]:
        name, _, right = re.sub(r"\s+[\u2013-]\s+right", "|right", text).partition("|")
        out.append({"company": name.strip(), "note": right.strip() or None})
    return out, part["text"][0] if part["text"] else None


def answer(args) -> tuple[list[dict], dict]:
    if args.command in ("timeline", "companies"):
        parts = sections(SOURCE.page(PROVIDERS))
        printed, day = updated(parts)
        meta = {"source_url": PROVIDERS, "latest_data": day, "page_updated": printed}
        if args.command == "timeline":
            return timeline(parts), meta
        results, intro = companies(parts)
        return results, {**meta, "meaning": intro}
    wanted = " ".join(getattr(args, "casino", []))
    if args.command == "casino" and len(re.sub(r"\W", "", plain(wanted))) < 2:
        raise InputError("Give the casino's name or web address")
    page = SOURCE.page(PLAYERS)
    printed, day = updated(sections(page))
    records, status, skipped = casinos(page)
    meta = {"source_url": PLAYERS, "latest_data": day, "page_updated": printed, "listed_total": len(records), "status_on_page": status,
            "partial": bool(skipped), "skipped_count": len(skipped), "skipped": skipped}
    if args.command == "list":
        return records, meta
    site = host(wanted)
    brand = plain(wanted).removesuffix(" casino").replace(" ", "") if plain(wanted).endswith(" casino") else None
    results = []
    for record in records:
        if site:  # an address must be the same one: look-alike addresses are common
            if any(site == known or site.endswith("." + known) for known in (record["website_host"], *record["other_hosts"])):
                results.append({**record, "match": "web address"})
        elif plain(wanted).replace(" ", "") == plain(record["name"]).replace(" ", ""):
            results.append({**record, "match": "name"})
        elif brand == plain(record["name"]).removesuffix(" online casino").replace(" ", ""):
            results.append({**record, "match": "part of the name"})
        elif matches(wanted, record["name"]) or plain(record["name"]).replace(" ", "").startswith(plain(wanted).replace(" ", "")):
            results.append({**record, "match": "part of the name"})
    exact = [record for record in results if record["match"] == "name"]
    results = exact or results
    return results, {**meta, "asked_for": wanted, "asked_as": "web address" if site else "name", "matches": len(results)}


def show(results: list[dict], meta: dict) -> None:
    print(f"DIA page updated {meta['page_updated'] or 'on an unknown date'}")
    if "status_on_page" in meta:
        status = meta["status_on_page"]
        if "asked_for" in meta and not results:
            print(f"{meta['asked_for']!r} matches none of the {meta['listed_total']} readable entries on DIA's list (searched by {meta['asked_as']})")
        for item in results:
            print(f"\n{item['name']} ({', '.join([item['website_host'], *item['other_hosts']])}). Apps: {', '.join(item['app_stores']) or item['app_text'] or 'not stated'}"
                  + (f"\n  Matched by {item['match']}" if item.get("match") else ""))
        print(f"\nDIA's words on this list: {' '.join(status['list_meaning'])}\n{status['licence_heading']}:")
        for text in status["licence_text"]:
            print(f"  {text}")
        if not results and status["other_casinos"]:
            print(f"{status['other_casinos_heading']}:\n  {status['other_casinos'][0]}")
        return
    if meta.get("meaning"):
        print(meta["meaning"])
    for item in results:
        if "company" in item:
            print(f"  {item['company']}" + (f": {item['note']}" if item["note"] else ""))
        else:
            print(f"\n{item['when']}: {item['activity']}\n  {item['description']}")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("casino", help="is this online casino on DIA's list, and what does DIA say about the list")
    one.add_argument("casino", nargs="+", metavar="NAME_OR_ADDRESS", help="for example Spin Casino, or spincasino.com")
    every = sub.add_parser("list", help="all online casinos on the list")
    dates = sub.add_parser("timeline", help="DIA's licensing timeline")
    names = sub.add_parser("companies", help="companies that won the right to apply for a licence")
    for command in (one, every, dates, names):
        command.add_argument("--json", action="store_true", help="print machine-readable JSON")
    return common.run(parser, argv, SOURCE, PUBLISHER, LICENCE, answer, show)


if __name__ == "__main__":
    raise SystemExit(main())
