#!/usr/bin/env python3
"""List free gambling harm support services in New Zealand from Safer Gambling Aotearoa."""
from __future__ import annotations

import re
import urllib.parse
from typing import Any

from runtime import InputError, Parser, SourceChanged, collect, fetch, given, plain, run, text_and_links

HOSTS = ("www.safergambling.org.nz",)
URL = "https://www.safergambling.org.nz/api/services/list"
PAGE = "https://www.safergambling.org.nz/taking-action/services-near-you"
PUBLISHER = "Safer Gambling Aotearoa, Health New Zealand | Te Whatu Ora"
UNDATED = "The source gives no date for any listing, so confirm hours and numbers with the service."

# How a listing says support is given. "Please phone for an appointment" is not phone counselling.
MENTIONS = {
    "phone": r"\bby phone\b|\bphone or video\b|\bvia\b[^.\n]*\btelephone\b",
    "video": r"\bvideo\b|\bvideo-stream\b|\bzoom\b|\bskype\b|\bmicrosoft teams\b",
    "face-to-face": r"\bface[ -]to[ -]face\b|\bin person\b|\bk[a\u0101]nohi ki te k[a\u0101]nohi\b|\bin their homes\b",
    "text": r"\bvia text\b|\bby text\b",
    "chat": r"\blive chat\b|\bchat online\b",
    "email": r"\bby (?:phone, )?email\b|\bby phone, email\b",
}
# A helpline is phone support, even when the listing does not add "by phone".
LABELS = {"phone": r"\bhelpline\b", "text": r"\btext\b", "chat": r"\bchat\b"}


def web_link(href: str) -> str | None:
    """A plain web address, with Outlook's tracking wrapper taken off."""
    parts = urllib.parse.urlsplit(href)
    if (parts.hostname or "").endswith("safelinks.protection.outlook.com"):
        href = urllib.parse.parse_qs(parts.query).get("url", [""])[0]
        parts = urllib.parse.urlsplit(href)
    if parts.scheme not in ("http", "https") or not parts.hostname or "." not in parts.hostname or "@" in parts.netloc:
        return None
    return href


def service(item: dict, regions: dict[str, dict]) -> dict[str, Any]:
    region = regions[item["term"]]
    name = " ".join(item["title"].split())
    if not name:
        raise ValueError("no name")
    contacts, hours = [], []
    for feature in item["features"]:
        label = " ".join(feature["k"].split())
        text, links = text_and_links(feature["v"] or "")
        if not text:
            continue
        entry: dict[str, Any] = {"label": label, "text": text}
        found = [link for link in map(web_link, links) if link]
        if found:
            entry["links"] = found
        (hours if re.match(r"availab", label, re.I) else contacts).append(entry)
    if not contacts:
        raise ValueError("no contact details")
    return {"id": item["nid"], "name": name, "region": region["name"], "region_maori": region["maori"],
            "availability": hours, "contacts": contacts, "description": text_and_links(item["body"] or "")[0] or None}


def words(row: dict) -> str:
    parts = [row["name"], row["description"] or ""]
    return "\n".join(parts + [e["text"] for e in row["availability"] + row["contacts"]])


def mentions(row: dict) -> list[str]:
    text = words(row)
    labels = " | ".join([row["name"], *(entry["label"] for entry in row["contacts"])])
    return [name for name, pattern in MENTIONS.items()
            if re.search(pattern, text, re.I) or (name in LABELS and re.search(LABELS[name], labels, re.I))]


def read(data: Any) -> tuple[list[dict], list[dict], list[dict]]:
    if not isinstance(data, dict) or not isinstance(data.get("regions"), dict) or not isinstance(data.get("items"), list):
        raise SourceChanged("the feed no longer has regions and items")
    # A region without a name is left out here, and its listings are then named in ``skipped``.
    regions = {key: {"name": r["lbl"], "maori": r.get("reo")} for key, r in data["regions"].items()
               if isinstance(r, dict) and plain(r.get("lbl"))}
    if not regions or not data["items"]:
        raise SourceChanged("the feed lists no regions or no services")
    rows, skipped = collect(data["items"], lambda item: service(item, regions), lambda item: item["title"])
    for row in rows:
        row["mentions"] = mentions(row)
    return list(regions.values()), rows, skipped


def pick_region(regions: list[dict], wanted: str) -> str:
    """A whole name, or a whole part of one such as "Wairarapa" in "Wellington / Wairarapa"."""
    want = plain(wanted)
    exact = [r["name"] for r in regions if want in (plain(r["name"]), plain(r["maori"]))]
    found = exact or [r["name"] for r in regions if f" {want} " in f" {plain(r['name'])} "]
    if len(found) == 1:
        return found[0]
    names = ", ".join(sorted(r["name"] for r in regions))
    raise InputError(f"{'More than one region matches' if found else 'No region called'} {wanted!r}. Regions: {names}. "
                     "For a town, choose its region, or use --search.")


def differing_text_numbers(rows: list[dict], shown: list[dict]) -> list[str]:
    notes = []
    for name in sorted({row["name"] for row in shown}):
        numbers: dict[str, list[str]] = {}
        for row in rows:
            for entry in row["contacts"]:
                if row["name"] == name and re.fullmatch(r"(?:free )?text", entry["label"], re.I):
                    numbers.setdefault(entry["text"], []).append(row["region"])
        if len(numbers) > 1:
            notes.append(f"{name}'s text number differs between listings: "
                         + "; ".join(f"{number} ({', '.join(places)})" for number, places in sorted(numbers.items())))
    return notes


def answer(args) -> tuple[list[dict], dict]:
    regions, rows, skipped = read(fetch(URL, HOSTS, as_json=True))
    extra: dict[str, Any] = {"directory_page": PAGE, "total": len(rows) + len(skipped), "skipped": skipped, "notes": [UNDATED]}
    if args.command == "regions":
        return [{"region": r["name"], "region_maori": r["maori"], "services": sum(row["region"] == r["name"] for row in rows)}
                for r in regions], extra
    found = rows
    if args.region:
        region = pick_region(regions, args.region)
        found = [row for row in found if row["region"] == region]
    if args.search:
        want = plain(args.search).split()
        found = [row for row in found if all(word in plain(words(row)) for word in want)]
    if args.mentions:
        extra["not_mentioned"] = [f"{row['name']} ({row['region']})" for row in found if args.mentions not in row["mentions"]]
        found = [row for row in found if args.mentions in row["mentions"]]
    if not found:
        extra["notes"].append("No listing matched. The national Gambling Helpline is listed in every region: use --region.")
    extra["notes"] += differing_text_numbers(rows, found)
    return found, extra


def show(args, results: list[dict], meta: dict) -> None:
    if args.command == "regions":
        for row in results:
            print(f"{row['region']}{' / ' + row['region_maori'] if row['region_maori'] else ''}: {row['services']} services")
        return
    print(f"{len(results)} of {meta['total']} listings")
    for row in results:
        print(f"\n{row['name']} ({row['region']})")
        for entry in row["availability"] + row["contacts"]:
            print(f"  {entry['label']}: " + entry["text"].replace("\n", " "))
        if row["description"]:
            print("  " + row["description"].replace("\n", " "))
    if meta.get("not_mentioned"):
        print(f"\nDo not mention {args.mentions} support: " + "; ".join(meta["not_mentioned"]))


def build() -> Parser:
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    services = commands.add_parser("services", help="list services", allow_abbrev=False)
    services.add_argument("--region", type=given, help="region name, see the regions command")
    services.add_argument("--search", type=given, help="words in the name, address or other text")
    services.add_argument("--mentions", choices=sorted(MENTIONS), help="only listings that mention this kind of support")
    services.add_argument("--json", action="store_true", help="machine-readable output")
    regions = commands.add_parser("regions", help="list the regions", allow_abbrev=False)
    regions.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(build, answer, show, name="nz-gambling-support", source_url=URL, publisher=PUBLISHER, licence=None, argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
