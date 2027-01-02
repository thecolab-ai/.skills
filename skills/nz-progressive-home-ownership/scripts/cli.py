#!/usr/bin/env python3
"""Rent-to-buy, shared ownership and leasehold providers, and homes settled, under the Progressive Home Ownership fund."""
from __future__ import annotations

import argparse
import re
from datetime import datetime
from typing import Any

from core import Parser, changed, empty_page, envelope, fetch_page, fold, modified, now, refuse, run, suggestions

NAME = "nz-progressive-home-ownership"
URL = "https://www.hud.govt.nz/our-work/progressive-home-ownership-fund"
PUBLISHER = "Ministry for Cities, Environment, Regions and Transport (housing website, hud.govt.nz)"
LICENCE = "CC BY 4.0 (mcert.govt.nz/copyright), except third-party material"
PROVIDERS = "progressive home ownership is already helping"
PARTNER = "first home partner"
SCHEMES = {
    "rent-to-buy": r"rent[ -]to[ -](?:buy|own)",
    "shared-ownership": r"shared (?:ownership|equity)",
    "leasehold": r"leasehold",
}
# How each provider list is labelled on the page, and the field it fills.
LABELS = {
    "pho scheme": "scheme", "total number of homes contracted": "homes_contracted",
    "number of homes settled": "homes_settled", "location": "locations",
}
NATIONWIDE = re.compile(r"\b(?:across|all of|throughout) (?:new zealand|nz|aotearoa)\b|\bnationwide\b", re.I)


def as_at(text: str) -> str | None:
    found = re.search(r"as at (\d{1,2} [A-Z][a-z]+ \d{4})", text)
    try:
        return datetime.strptime(found[1], "%d %B %Y").date().isoformat() if found else None
    except ValueError:
        return None


def blocks(markup: str) -> list[tuple[str, list[Any]]]:
    """(section heading, its elements) for each h2 in the page's text boxes."""
    page = empty_page.read(markup)
    found = []
    for box in page.find("main div.typography"):
        current: list[Any] | None = None
        for node in [child for child in box.children if not isinstance(child, str)]:
            lines = page.lines(node, certain=True)
            if node.tag == "h2":
                current = []
                found.append((" ".join(lines), current))
            elif current is not None:
                current.append((node.tag, lines))
    return found


def section(markup: str, start: str) -> list[Any]:
    found = [body for heading, body in blocks(markup) if fold(heading).startswith(start)]
    if len(found) != 1:
        raise changed(f"the section starting '{start}' was not found once on the page", URL)
    return found[0]


def count(text: str) -> int | None:
    found = re.match(r"(\d{1,3}(?:,\d{3})+|\d+)(?![\d,.])", text)
    return int(found[1].replace(",", "")) if found else None


def read_providers(markup: str) -> tuple[list[dict[str, Any]], str | None, list[str], list[str]]:
    """(records, date of the figures, records that could not be used, records with a gap)."""
    records, skipped, gaps, dated, name = [], [], [], None, None
    for tag, lines in section(markup, PROVIDERS):
        text = " ".join(lines)
        if tag == "h3":
            if name:
                skipped.append(f"{name}: no list of figures")
            name = text
        elif tag == "ul" and name:
            row: dict[str, Any] = {"provider": name}
            for line in lines:
                label, _colon, value = line.partition(":")
                field, value = LABELS.get(fold(label)), value.strip()
                if field in ("homes_contracted", "homes_settled"):
                    row[field] = count(value)
                elif field == "locations":
                    row[field] = [place.strip() for place in re.split(r",|\band\b", value) if place.strip()]
                elif field:
                    row[field] = value
            if not row.get("scheme") and not row.get("locations"):
                skipped.append(f"{name}: list not understood: {text[:120]}")
            else:
                missing = [field for field in LABELS.values() if row.get(field) in (None, "", [])]
                for field in missing:
                    row[field] = None if field != "locations" else []
                if missing:
                    gaps.append(f"{name}: {', '.join(missing)}")
                records.append(row)
            name = None
        elif not name:
            dated = dated or as_at(text)
    if name:
        skipped.append(f"{name}: no list of figures")
    if not records or all(row["homes_settled"] is None for row in records):
        raise changed("no provider figures were found on the page", URL)
    return records, dated, skipped, gaps


def fund_statement(markup: str) -> str | None:
    """The page's own sentence on whether the fund takes applications."""
    page = empty_page.read(markup)
    text = " ".join(page.lines(certain=True))
    found = re.search(r"This fund closed on [^.]{4,40}\.(?: We are no longer accepting new applications\.)?", text)
    return found[0] if found else None


def names(text: str, wanted: str) -> bool:
    wanted = re.sub(r" (city|district|region)$", "", fold(wanted))
    return f" {wanted} " in f" {fold(text)} "


def handle(args: argparse.Namespace) -> dict[str, Any]:
    markup = fetch_page(URL)
    retrieved = now()
    warnings: list[str] = []
    skipped: list[str] = []
    extra: dict[str, Any] = {"page_changed": modified(markup)}
    statement = fund_statement(markup)
    if args.command == "providers":
        records, dated, skipped, gaps = read_providers(markup)
        extra["providers_on_page"] = len(records)
        if gaps:
            extra["partial"] = True
            warnings.append(f"INCOMPLETE: a figure or place is missing on the page for {'; '.join(gaps)}.")
        results = records
        if args.provider:
            results = [row for row in results if names(row["provider"], args.provider)]
            if not results:
                raise refuse(f"no provider on the page is named '{args.provider}'. Leave out --provider for all of them.{suggestions(args.provider, [row['provider'] for row in records])}")
        if args.scheme:
            results = [row for row in results if re.search(SCHEMES[args.scheme], row["scheme"] or "", re.I)]
        if args.area:
            matched, unmatched = [], []
            for row in results:
                places = [place for place in row["locations"] if names(place, args.area)]
                wide = [place for place in row["locations"] if NATIONWIDE.search(place)]
                if places or wide:
                    matched.append(dict(row, matched_locations=places or wide))
                else:
                    unmatched.append(f"{row['provider']}: {', '.join(row['locations'])}")
            results = matched
            extra["not_matched"] = unmatched
            warnings.append(f"Places are matched as the page types them, and many are suburbs or small towns: a provider listed only under a suburb is not "
                            f"found by its city's name. Check meta.not_matched for places near '{args.area}' before saying who delivers there.")
        warnings.append("Counts are for all of a provider's locations together, not for each place. They do not mean homes are available now.")
        extra["fund_statement"] = statement
        warnings.append(f"The page says: {statement}" if statement else "The page no longer says whether the fund is closed; check it before answering that.")
    else:
        lines = [line for _tag, body in section(markup, PARTNER) for line in body]
        text = " ".join(lines)
        figures = {fold(line.partition(":")[0]): line.partition(":")[2].strip() for line in lines if ":" in line}
        dated = as_at(text)
        said = [line for line in lines if re.search(r"application|subscribed|closed|open", line, re.I)]
        row = {
            "scheme": "First Home Partner (Kāinga Ora)", "homes_contracted": count(figures.get("total number of homes contracted", "")),
            "homes_settled": count(figures.get("number of homes settled", "")), "page_says": " ".join(said) or None,
        }
        if row["homes_contracted"] is None and row["homes_settled"] is None:
            raise changed("the First Home Partner figures were not found on the page", URL)
        if None in row.values():
            extra["partial"] = True
            warnings.append(f"INCOMPLETE: not found on the page: {', '.join(key for key, value in row.items() if value is None)}.")
        results = [row]
    if not dated:
        warnings.append("The page no longer gives a date for these figures.")
    return envelope(results, url=URL, publisher=PUBLISHER, licence=LICENCE, retrieved_at=retrieved, latest=dated, warnings=warnings,
                    skipped=skipped, latest_data_meaning="the page's 'as at' date for the counts" if dated else None, **extra)


def show(args: argparse.Namespace, payload: dict[str, Any]) -> None:
    def shown(value: Any) -> str:
        return "not stated" if value is None else f"{value:,}"

    for row in payload["results"]:
        print(f"{row.get('provider') or row['scheme']}: {shown(row['homes_settled'])} settled of {shown(row['homes_contracted'])} contracted"
              + (f"; {row['scheme'] or 'scheme not stated'}; {', '.join(row['locations']) or 'no location'}" if "provider" in row else f"; {row['page_says']}"))
    if not payload["results"]:
        print("No matching providers.")
    if payload["meta"].get("not_matched"):
        print("Listed elsewhere: " + "; ".join(payload["meta"]["not_matched"]))


def build_parser() -> Parser:
    parser = Parser(prog=NAME, description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    providers = sub.add_parser("providers", help="providers with their scheme, locations and homes contracted and settled")
    providers.add_argument("--area", help="town, city or suburb as the page lists it, such as Hamilton")
    providers.add_argument("--provider", help="provider name or part of it")
    providers.add_argument("--scheme", choices=tuple(SCHEMES))
    partner = sub.add_parser("first-home-partner", help="totals for the separate Kāinga Ora shared ownership scheme")
    for command in (providers, partner):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(NAME, build_parser(), handle, show, argv, source_url=URL, publisher=PUBLISHER)


if __name__ == "__main__":
    raise SystemExit(main())
