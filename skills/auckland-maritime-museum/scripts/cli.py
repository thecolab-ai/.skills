#!/usr/bin/env python3
"""Canonical Python CLI for auckland-maritime-museum."""
from __future__ import annotations

import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import unquote, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

SOURCE_URL = "https://www.maritimemuseum.co.nz/visit/admission"
PUBLISHER = "New Zealand Maritime Museum"
LICENCE = "New Zealand Maritime Museum. Express written permission required for use of site material."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


GROUPS = {
    "Auckland Residents Heritage Sailing": ("resident", "sailing"),
    "Auckland Visitors Museum Entry": ("visitor", "entry"),
    "Auckland Visitors Heritage Sailing": ("visitor", "sailing"),
}
NOTE = ("NZD. Auckland time (Pacific/Auckland). Effective date, temporary changes and sailing "
        "availability unknown. Admission page only. Vessel conditions may differ.")
CATEGORIES = ("Adults", "Seniors/Students", "Children", "Family Pass")
TIME = r"(?:1[012]|[1-9])(?::[0-5]\d)?[ap]m"
DELETED = re.compile(r"<(?:s|strike|del)\b|<[^>]*(?:\shidden\b|display\s*:\s*none|visibility\s*:\s*hidden|line-through)", re.I)


PAGING = re.compile(
    r"""<(?:a|link)\b[^>]*?(?:\srel\s*=\s*['"]?(?:[\w-]+\s+)*next\b|[?&](?:amp;)?(?:page|offset|start)=\d)""",
    re.I,
)


def endpoint(url):
    parts = urlsplit(url)
    path = tuple(unquote(segment) for segment in parts.path.removesuffix("/").split("/"))
    return parts.scheme, parts.hostname, parts.port or 443, path, parts.query


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if endpoint(final) != endpoint(url):
        raise ValueError("Redirect changed the requested URL")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    text = html.unescape(re.sub(r"<[^>]*>", " ", text)).replace("\u200b", "")
    return " ".join(text.split())


def one(pattern, text):
    hits = re.findall(pattern, text, re.S | re.I)
    if len(hits) != 1:
        raise ValueError("Missing or repeated admission field")
    return hits[0]


def ticket_list(block):
    opening, items = one(r"(<ul\b[^>]*>)(.*?)</ul>", block)
    if DELETED.search(opening):
        raise ValueError("Hidden ticket list")
    return items


DASH = r"[-\u2010-\u2015\u2212]"


def conditions(terms):
    lines = [clean(x).rstrip("\\") for x in re.findall(r"<li\b[^>]*>(.*?)</li>", terms, re.S)]
    text = "\n".join(lines)
    if (DELETED.search(terms) or "Heritage sailings include Museum entry." not in text
            or "All children must be accompanied by a supervising adult at all times" not in lines):
        raise ValueError("Changed inclusions or proof requirements")
    resident = one(r"(?m)^Auckland region residents must show valid proof of address[^\n]*", text)
    concession = one(r"(?m)^Seniors / Students must have proof of their status[^\n]*", text)
    admission = [line for line in lines if plain(line).startswith("pre bookings of admission ")]
    minimum = None
    if admission:
        rule, = admission
        minimum = int(one(r"^pre bookings of admission is only available for groups of ([1-9]\d*) or more$",
                          plain(rule).rstrip(".")))
    family = one(r"Family passes can be made up of ([^\n]+)", text)
    excluded = one(r"Family Passes do not apply to ([^\n]+)", text)
    ages, free = one(rf"Children: (\d+ *{DASH} *\d+ years) old \((\d+) years and under are free\)", text)
    return dict(proof_details=[resident, concession], admission_prebooking_min_group=minimum,
                family_groups=family, family_pass_excludes=excluded, child_ages=ages,
                free_through_age=int(free), proof_required="Auckland address for residents, status for seniors/students",
                child_supervision="A supervising adult must accompany all children at all times.",
                heritage_sailing_includes_entry=True)


def parse(page):
    page = visible_html(page, prices=True, retain_hidden=r'<li\b')
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if re.search(r"\b(?:service unavailable|under maintenance|unable to load|failed to load|server error)\b",
                 clean(page), re.I):
        raise ValueError("Admission page unavailable")
    canonical = one(r'rel="canonical" href="([^"]+)"', page)
    if (endpoint(canonical) != endpoint(SOURCE_URL) or "</footer>" not in page or "</html>" not in page
            or PAGING.search(page)):
        raise ValueError("Unexpected or incomplete museum page")
    content = one(r'<div class="title-text">Admission</div>(.*?)<footer\b', page)
    intro, costs, rules = re.split(r"Ticket types and cost|Ticket terms and conditions", content)
    if ("\ufffd" in intro + rules or DELETED.search(intro)
            or "Museum entry is FREE for all Auckland residents with proof of address" not in clean(intro)):
        raise ValueError("Changed resident entry conditions")
    hours = one(rf"open every day except (.+?) from ({TIME}) *{DASH} *({TIME}) \(final entry ({TIME})\)", clean(intro))
    terms = conditions(ticket_list(rules.split("</main>", 1)[0]))
    terms["regular_hours"] = dict(zip(("daily_except", "open", "close", "final_entry"), hours))
    blocks = costs.split('<div class="accordion-item">')[1:]
    if not blocks or len(blocks) != costs.count("accordion-item-content"):
        raise ValueError("Unexpected ticket panels")
    rows = [dict(audience="resident", ticket="entry", category="All with proof of address", price_nzd="Free")]
    seen, skipped = set(), []
    for block in blocks:
        heading = clean(one(r'<h3 class="accordion-item-title[^"]*">(.*?)</h3>', block))
        if heading not in GROUPS or heading in seen:
            raise ValueError("Changed ticket groups")
        seen.add(heading)
        audience, ticket = GROUPS[heading]
        prices = ticket_list(block)
        items = re.findall(r"<li\b[^>]*>.*?</li>", prices, re.S)
        if not items or len(items) != prices.count("<li") or len(items) != prices.count("</li>"):
            raise ValueError("Incomplete price rows")
        fares = []
        for index, item in enumerate(items, 1):
            text = clean(item)
            category = next((name for name in CATEGORIES
                             if text.casefold().startswith(name.casefold())), None)
            match = re.fullmatch(r"([^$]+?) \$ *([0-9]+(?:\.[0-9]{2})?)", text)
            if not match or DELETED.search(item) or category is None or "\ufffd" in item:
                skipped.append(f"{heading} row {index}" + (f" ({category})" if category else ""))
                continue
            fares.append((index, category, match))
        labels = Counter(category for _, category, _ in fares)
        for index, category, match in fares:
            if labels[category] > 1:
                skipped.append(f"{heading} row {index} ({category}, duplicate)")
                continue
            rows.append(dict(audience=audience, ticket=ticket, category=match[1], price_nzd="$" + match[2]))
        if len(fares) == len(items):
            for missing in sorted(set(CATEGORIES) - labels.keys()):
                skipped.append(f"{heading} missing {missing}")
    if seen != GROUPS.keys():
        raise ValueError("Missing ticket group")
    return rows, skipped, terms


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--ticket", type=plain, choices=("entry", "sailing"))
    parser.add_argument("--audience", type=plain, choices=("resident", "visitor"))
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        page = fetch_text(SOURCE_URL, allowed_hosts={"www.maritimemuseum.co.nz"},
                                  timeout=15, max_bytes=500000)
        rows, skipped, terms = parse(page)
        selected = [r for r in rows if (not args.ticket or r["ticket"] == args.ticket)
                    and (not args.audience or r["audience"] == args.audience)]
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        meta.update(note=NOTE, data_date=None, currency="NZD", timezone="Pacific/Auckland",
                    total=None if skipped else len(rows), returned=len(selected), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, **terms)
        if not selected:
            return error_envelope(6, "No verified prices for that group. Rates unknown.", meta)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify museum admission page: {exc}", meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{publisher} | retrieved {retrieved_at}\n{source_url}\n{note}".format(**meta))
        print("Daily {open} to {close}, final entry {final_entry}, except {daily_except}".format(**meta["regular_hours"]))
        for detail in meta["proof_details"]:
            print(detail)
        if meta["admission_prebooking_min_group"] is not None:
            print("Admission pre-booking only for groups of", meta["admission_prebooking_min_group"], "or more")
        print("Children {child_ages}, free through age {free_through_age}".format(**meta))
        print(meta["child_supervision"])
        print("Family pass: {family_groups}. Excludes {family_pass_excludes}.".format(**meta))
        print("Heritage sailing includes museum entry. Showing", meta["returned"], "of", meta["total"] or "unknown")
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], " | ".join(meta["skipped"]))
        for row in data["results"]:
            print("{audience} | {ticket} | {category} | {price_nzd}".format(**row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
