#!/usr/bin/env python3
"""Organisations that provide Sustaining Tenancies support, by town and region."""
from __future__ import annotations

import argparse
import re
from typing import Any

from core import Parser, changed, empty_page, envelope, fetch_page, fold, modified, now, refuse, run, suggestions

NAME = "nz-sustaining-tenancies"
URL = "https://www.hud.govt.nz/funding-and-support/accessing-sustaining-tenancies"
PUBLISHER = "Ministry for Cities, Environment, Regions and Transport (housing website, hud.govt.nz)"
LICENCE = "CC BY 4.0 (mcert.govt.nz/copyright), except third-party material"
SECTION = "find-sustaining-tenancies-support-services"
# Provider, then its places. The page types a hyphen with a normal or a no-break space around it.
ENTRY = re.compile(r"(?P<provider>.+?)\s+[-–—]\s*(?P<areas>\S.*)")


def parse(markup: str) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """(entries, regional headings, paragraphs that could not be read)."""
    page = empty_page.read(markup)
    regions, entries, skipped = [], [], []
    for item in page.find(f"#{SECTION} details"):
        heading = [line for node in item.walk() if node.tag == "h3" for line in page.lines(node, certain=True)]
        body = [node for node in item.walk() if "details__content" in node.classes()]
        if len(heading) != 1 or len(body) != 1:
            raise changed("a regional list has no single heading and body", URL)
        regions.append(heading[0])
        for line in page.lines(body[0], certain=True):
            found = ENTRY.fullmatch(line)
            if not found:
                skipped.append(f"{heading[0]}: {line[:120]}")
                continue
            entries.append({
                "provider": found["provider"].strip(),
                "region": heading[0],
                "service_areas": [area.strip(" .") for area in re.split(r",|;", found["areas"]) if area.strip(" .")],
                "published_text": line,
            })
    if not entries:
        raise changed("the provider list was not found on the page", URL)
    return entries, regions, skipped


def names(place: str, wanted: str) -> bool:
    """Whole words only: "Hutt" finds Lower Hutt, "Nap" does not find Napier. "Porirua City" is read as Porirua."""
    wanted = re.sub(r" (city|district|region)$", "", fold(wanted))
    return f" {wanted} " in f" {fold(place)} "


def choose_region(wanted: str, regions: list[str]) -> str:
    exact = [region for region in regions if fold(region) == fold(wanted)]
    found = exact or [region for region in regions if names(region, wanted)]
    if len(found) != 1:
        raise refuse(f"'{wanted}' is not one of the page's regional headings: {', '.join(regions)}.")
    return found[0]


def handle(args: argparse.Namespace) -> dict[str, Any]:
    markup = fetch_page(URL)
    retrieved = now()
    entries, regions, skipped = parse(markup)
    latest = modified(markup)
    dated = f"The ministry last changed this page on {latest}." if latest else "The page does not say when it was last changed."
    warnings = [f"{dated} It gives no contact details and does not say whether a provider has room now."]
    extra: dict[str, Any] = {}
    if args.command == "regions":
        results: list[Any] = [
            {"region": region, "providers": len({e["provider"] for e in entries if e["region"] == region}),
             "service_areas": sorted({area for e in entries if e["region"] == region for area in e["service_areas"]}, key=fold)}
            for region in regions
        ]
    elif args.command == "access":
        results = [{"heading": heading, "text": text} for heading, text in access_text(markup)]
    else:
        results = entries
        extra["entries_on_page"] = len(entries)
        if args.region:
            region = choose_region(args.region, regions)
            results = [entry for entry in results if entry["region"] == region]
        if args.provider:
            results = [entry for entry in results if names(entry["provider"], args.provider)]
            if not results and not any(names(entry["provider"], args.provider) for entry in entries):
                known = sorted({entry["provider"] for entry in entries}, key=fold)
                raise refuse(f"no provider on the page is named '{args.provider}'.{suggestions(args.provider, known)}")
        if args.area:
            in_scope = results
            results = [dict(entry, matched_areas=[area for area in entry["service_areas"] if names(area, args.area)]) for entry in in_scope]
            results = [entry for entry in results if entry["matched_areas"]]
            others = [entry for entry in in_scope if names(entry["region"], args.area)
                      and not any(names(area, args.area) for area in entry["service_areas"])]
            if others:
                warnings.append(f"{len(others)} more entries sit under the regional heading '{others[0]['region']}' without naming '{args.area}': "
                                f"use --region \"{others[0]['region']}\" to see them.")
            if not results:
                warnings.append(f"No entry names '{args.area}'. That does not prove nobody covers it: the page lists main towns, not every suburb. "
                                f"Try the nearest town, or --region with one of: {', '.join(regions)}.")
    return envelope(results, url=URL, publisher=PUBLISHER, licence=LICENCE, retrieved_at=retrieved, latest=latest,
                    warnings=warnings, skipped=skipped, latest_data_meaning="date the page was last changed" if latest else None, **extra)


def access_text(markup: str) -> list[tuple[str, str]]:
    """The page's own words on who the service is for and how a tenant reaches it."""
    page = empty_page.read(markup)
    found: list[tuple[str, str]] = []
    for box in page.find("div.elementcontent div.typography"):
        heading, lines = None, []
        for node in [child for child in box.children if not isinstance(child, str)]:
            if node.tag == "h2":
                if heading:
                    found.append((heading, "\n".join(lines)))
                heading, lines = " ".join(page.lines(node, certain=True)), []
            else:
                lines += page.lines(node, certain=True)
        if heading:
            found.append((heading, "\n".join(lines)))
    wanted = [(heading, text) for heading, text in found if text and re.search(r"\bwho is\b|\bhow tenants can access\b", heading, re.I)]
    if len(wanted) != 2:
        raise changed("the page's 'who is it for' and 'how to access' sections were not found", URL)
    return wanted


def show(args: argparse.Namespace, payload: dict[str, Any]) -> None:
    for row in payload["results"]:
        if args.command == "regions":
            print(f"{row['region']} (providers: {row['providers']}): {', '.join(row['service_areas'])}")
        elif args.command == "access":
            print(f"{row['heading']}\n{row['text']}\n")
        else:
            print(f"{row['provider']} - {', '.join(row['service_areas'])} [{row['region']}]")
    if not payload["results"]:
        print("No matching entries.")


def build_parser() -> Parser:
    parser = Parser(prog=NAME, description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    providers = sub.add_parser("providers", help="provider entries, filtered by town, region or provider")
    providers.add_argument("--area", help="town, city or part of Auckland, such as Porirua or 'West Auckland'")
    providers.add_argument("--region", help="one of the page's regional headings")
    providers.add_argument("--provider", help="provider name or part of it")
    regions = sub.add_parser("regions", help="regional headings with the places named under each")
    access = sub.add_parser("access", help="who the service is for and how tenants reach it, in the ministry's words")
    for command in (providers, regions, access):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(NAME, build_parser(), handle, show, argv, source_url=URL, publisher=PUBLISHER)


if __name__ == "__main__":
    raise SystemExit(main())
