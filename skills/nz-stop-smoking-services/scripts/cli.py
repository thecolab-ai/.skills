#!/usr/bin/env python3
"""List stop smoking services in New Zealand from the Smokefree Aotearoa directory."""
from __future__ import annotations

import re
from typing import Any

from runtime import InputError, Parser, SourceChanged, collect, fetch, given, plain, run, text_and_links

HOSTS = ("www.smokefree.org.nz",)
URL = "https://www.smokefree.org.nz/api/services/list"
PAGE = "https://www.smokefree.org.nz/quit/help-and-support/find-a-stop-smoking-service"
PUBLISHER = "Smokefree Aotearoa, Health New Zealand | Te Whatu Ora"
UNDATED = "The source gives no date for any listing, so confirm details with the service."

MENTIONS = {
    "home-visits": r"\bhome visits?\b|\b(?:in your|at) home\b",
    "workplace": r"\bworkplaces?\b",
    "mobile": r"\bmobile\b",
    "face-to-face": r"\bface[ -]to[ -]face\b|\bkanohi[ -]ki[ -]te[ -]kanohi\b",
    "group": r"\bgroups?\b",
    "phone": r"\bphone\b",
    "text": r"\btext(?:ing)?\b",
    "video": r"\bvideo(?:ing)?\b",
    "nrt": r"\bnrt\b|\bnicotine (?:replacement|patches)\b",
}


def service(item: dict, regions: dict[str, dict]) -> dict[str, Any]:
    region = regions[item["term"]]
    name = " ".join(item["title"].split())
    if not name:
        raise ValueError("no name")
    row: dict[str, Any] = {"id": item["nid"], "name": name, "region": region["name"], "region_maori": region["maori"]}
    for field in ("phone", "email", "website"):
        value = " ".join(re.sub("[\u200b\ufeff]", "", item[field] or "").split())
        row[field] = value or None
    if not (row["phone"] or row["email"] or row["website"]):
        raise ValueError("no contact details")
    row["branches"] = [" ".join(branch["title"].split()) for branch in item["branches"]]
    row["description"] = text_and_links(item["body"] or "")[0] or None
    said = f"{name}\n{row['description'] or ''}"
    row["mentions"] = [key for key, pattern in MENTIONS.items() if re.search(pattern, said, re.I)]
    return row


def read(data: Any) -> tuple[list[dict], list[dict], list[dict]]:
    if not isinstance(data, dict) or not isinstance(data.get("regions"), dict) or not isinstance(data.get("items"), list):
        raise SourceChanged("the feed no longer has regions and items")
    # A region without a name is left out here, and its listings are then named in ``skipped``.
    regions = {key: {"name": r["lbl"], "maori": r.get("reo")} for key, r in data["regions"].items()
               if isinstance(r, dict) and plain(r.get("lbl"))}
    if not regions or not data["items"]:
        raise SourceChanged("the feed lists no regions or no services")
    rows, skipped = collect(data["items"], lambda item: service(item, regions), lambda item: item["title"])
    return list(regions.values()), rows, skipped


def pick_region(regions: list[dict], wanted: str) -> str:
    """A whole name, or a whole part of one such as "Whanganui" in "Manawatu-Whanganui"."""
    want = plain(wanted)
    exact = [r["name"] for r in regions if want in (plain(r["name"]), plain(r["maori"]))]
    found = exact or [r["name"] for r in regions if f" {want} " in f" {plain(r['name'])} "]
    if len(found) == 1:
        return found[0]
    names = ", ".join(sorted(r["name"] for r in regions))
    raise InputError(f"{'More than one region matches' if found else 'No region called'} {wanted!r}. Regions: {names}. "
                     "For a town, choose its region, or use --search.")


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
        found = [row for row in found
                 if all(word in plain(" ".join([row["name"], row["description"] or "", *row["branches"]])) for word in want)]
    if args.mentions:
        extra["not_mentioned"] = [f"{row['name']} ({row['region']})" for row in found if args.mentions not in row["mentions"]]
        found = [row for row in found if args.mentions in row["mentions"]]
    if not found:
        extra["notes"].append("No listing matched. Many towns are covered by a regional service without being named: use --region.")
    return found, extra


def show(args, results: list[dict], meta: dict) -> None:
    if args.command == "regions":
        for row in results:
            print(f"{row['region']}{' / ' + row['region_maori'] if row['region_maori'] else ''}: {row['services']} services")
        return
    print(f"{len(results)} of {meta['total']} listings")
    for row in results:
        print(f"\n{row['name']} ({row['region']})")
        for field in ("phone", "email", "website"):
            if row[field]:
                print(f"  {field.capitalize()}: {row[field]}")
        if row["branches"]:
            print("  Branches: " + ", ".join(row["branches"]))
        if row["description"]:
            print("  " + row["description"].replace("\n", " "))
    if meta.get("not_mentioned"):
        print(f"\nDo not mention {args.mentions}: " + "; ".join(meta["not_mentioned"]))


def build() -> Parser:
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    services = commands.add_parser("services", help="list services", allow_abbrev=False)
    services.add_argument("--region", type=given, help="region name, see the regions command")
    services.add_argument("--search", type=given, help="words in the name, description or branch names")
    services.add_argument("--mentions", choices=sorted(MENTIONS), help="only listings that mention this kind of support")
    services.add_argument("--json", action="store_true", help="machine-readable output")
    regions = commands.add_parser("regions", help="list the regions", allow_abbrev=False)
    regions.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(build, answer, show, name="nz-stop-smoking-services", source_url=URL, publisher=PUBLISHER, licence=None, argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
