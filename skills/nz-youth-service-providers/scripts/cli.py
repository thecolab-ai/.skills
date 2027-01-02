#!/usr/bin/env python3
"""Find Youth Service providers in New Zealand by the area they cover."""
from __future__ import annotations

import json
import re
from typing import Any

from runtime import InputError, Parser, SourceChanged, collect, fetch, given, plain, run

HOSTS = ("www.youthservice.govt.nz",)
URL = "https://www.youthservice.govt.nz/find-your-nearest-provider"
PUBLISHER = "Youth Service, Ministry of Social Development"
LICENCE = "CC BY 4.0 (https://www.youthservice.govt.nz/ys/privacy-disclaimer-and-copyright)"
UNDATED = "The source gives no date for any listing, so confirm details with the provider."
LIMIT = re.compile(r"\b(?:NEET|YP|YPP|YP/YPP) only\b")


def tidy(value: str | None) -> str | None:
    return " ".join((value or "").split()).strip(" ,") or None


def place(text: str | None) -> str:
    return re.sub(r"\bmt\b", "mount", plain(text))


def has(text: str | None, wanted: str) -> bool:
    """Whole words in the order given, so "Eden" is found in "Mount Eden" but not in "Edendale"."""
    return f" {place(wanted)} " in f" {place(text)} "


def embedded(page: str, name: str) -> list:
    found = re.findall(rf'<script\b[^>]*\bid="{name}"[^>]*>(.*?)</script>', page, re.S)
    if len(found) != 1:
        raise SourceChanged(f"the page no longer holds {name}")
    data = json.loads(found[0])
    if not isinstance(data, list) or not data:
        raise SourceChanged(f"{name} is empty or has a new shape")
    return data


def provider(item: dict, regions: list[str]) -> dict[str, Any]:
    if item["region"] not in regions or not tidy(item["title"]):
        raise ValueError(f"no name or unknown region {item['region']!r}")
    areas = [tidy(area) for area in re.split(r",(?![^()]*\))", item["areas"] or "") if tidy(area)]
    if not (tidy(item["phone"]) or tidy(item["email"]) or tidy(item["website"])):
        raise ValueError("no contact details")
    about = tidy(item["description"])
    limit = LIMIT.search(about or "")
    return {"id": item["id"], "name": tidy(item["title"]), "region": item["region"], "areas_covered": areas,
            "limits": limit[0] if limit else None, "description": about, "phone": tidy(item["phone"]),
            "email": tidy(item["email"]), "website": tidy(item["website"]), "office_address": tidy(item["address"])}


def read(page: str) -> tuple[list[str], list[dict], dict]:
    # A region without a name is left out here, and its providers are then named in ``skipped``.
    regions = [region["name"] for region in embedded(page, "find-your-regions-data")
               if isinstance(region, dict) and plain(region.get("name"))]
    records = embedded(page, "find-your-provider-data")
    general = [r for r in records if isinstance(r, dict) and plain(r.get("title")) == "youth service"]
    providers = [r for r in records if r not in general]
    rows, skipped = collect(providers, lambda item: provider(item, regions), lambda item: item["title"])
    extra: dict[str, Any] = {"total": len(providers), "skipped": skipped, "notes": [UNDATED]}
    if general:
        extra["general_enquiries"] = {"phone": tidy(general[0].get("phone")), "description": tidy(general[0].get("description"))}
    shown = page.count('class="find-your-region__block"')
    if shown != len(records):
        extra["partial"] = True
        extra["notes"].append(f"The page shows {shown} listings but its data holds {len(records)}, so some may be missing.")
    return regions, rows, extra


def pick_region(regions: list[str], wanted: str) -> str:
    want = plain(wanted)
    found = [r for r in regions if plain(r) == want] or [r for r in regions if has(r, wanted)]
    if len(found) == 1:
        return found[0]
    raise InputError(f"{'More than one region matches' if found else 'No region called'} {wanted!r}. Regions: "
                     + ", ".join(regions) + ". For a suburb or town, use the area command.")


def by_area(rows: list[dict], regions: list[str], wanted: str, extra: dict) -> list[dict]:
    found = []
    for row in rows:
        matched = [area for area in row["areas_covered"] if has(area, wanted)]
        if matched:
            found.append({**row, "matched_areas": matched})
    ids = {row["id"] for row in found}
    extra["office_only"] = [f"{row['name']} (covers {', '.join(row['areas_covered']) or 'not stated'})"
                            for row in rows if row["id"] not in ids and has(row["office_address"], wanted)]
    if not found:
        extra["notes"].append(f"No provider lists {wanted!r} as an area it covers. Try a nearby suburb, the town or the "
                              "providers command with a region, or call general enquiries.")
    unsaid = [row["name"] for row in rows if not row["areas_covered"]]
    if unsaid:
        extra["notes"].append("These providers do not say which areas they cover: " + ", ".join(unsaid))
    if any(has(region, wanted) for region in regions):
        extra["notes"].append(f"{wanted!r} is also a region: providers --region lists every provider in it.")
    return found


def answer(args) -> tuple[list[dict], dict]:
    regions, rows, extra = read(fetch(URL, HOSTS))
    if args.command == "regions":
        return [{"region": name, "providers": sum(row["region"] == name for row in rows)} for name in regions], extra
    if args.command == "area":
        return by_area(rows, regions, args.name, extra), extra
    found = rows
    if args.region:
        region = pick_region(regions, args.region)
        found = [row for row in found if row["region"] == region]
    if args.search:
        want = place(args.search).split()
        found = [row for row in found if all(word in place(" ".join(
            [row["name"], row["description"] or "", row["office_address"] or "", *row["areas_covered"]])) for word in want)]
    if not found:
        extra["notes"].append("No provider matched.")
    return found, extra


def show(args, results: list[dict], meta: dict) -> None:
    if args.command == "regions":
        for row in results:
            print(f"{row['region']}: {row['providers']} providers")
        return
    print(f"{len(results)} of {meta['total']} providers")
    for row in results:
        print(f"\n{row['name']} ({row['region']})")
        if row["description"]:
            print(f"  {row['description']}")
        print("  Areas covered: " + (", ".join(row["areas_covered"]) or "not stated"))
        for label, field in (("Phone", "phone"), ("Email", "email"), ("Website", "website"), ("Office", "office_address")):
            if row[field]:
                print(f"  {label}: {row[field]}")
    if meta.get("office_only"):
        print("\nOffice there, but does not list it as covered: " + "; ".join(meta["office_only"]))
    if meta.get("general_enquiries"):
        print(f"\nGeneral enquiries: {meta['general_enquiries']['phone']}")


def build() -> Parser:
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    area = commands.add_parser("area", help="find providers that cover a suburb or town", allow_abbrev=False)
    area.add_argument("name", type=given, help='suburb or town, e.g. "Glen Innes"')
    providers = commands.add_parser("providers", help="list providers", allow_abbrev=False)
    providers.add_argument("--region", type=given, help="region name, see the regions command")
    providers.add_argument("--search", type=given, help="words in the name, areas or address")
    regions = commands.add_parser("regions", help="list the regions", allow_abbrev=False)
    for command in (area, providers, regions):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(build, answer, show, name="nz-youth-service-providers", source_url=URL, publisher=PUBLISHER,
               licence=LICENCE, argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
