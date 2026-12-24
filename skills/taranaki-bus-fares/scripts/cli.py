#!/usr/bin/env python3
"""Canonical Python CLI for taranaki-bus-fares."""
from __future__ import annotations

import html
import argparse
import json
import unicodedata
import re
from html import unescape
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

SOURCE_URL = "https://www.tepahi.govt.nz/bus-fares-and-bee-card/bus-fares-and-concessions/"
PUBLISHER = "Taranaki Regional Council"
LICENCE = "© Taranaki Regional Council and its licensors. No open licence stated."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def text(html):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())


def elements(tag, html):
    parts = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", html, re.S)
    if not parts or len(parts) != len(re.findall(rf"<{tag}\b", html)):
        raise ValueError(f"missing or incomplete fare {tag}")
    return parts


ZONES = ["1", "2", "3", "4"]
EXAMPLE_COUNT = 9
HEADINGS = ["Zones travelled", "Youth 5-18 years", "Adult 19+ years", "Community Connect"]
CARDS = ["Bee Card", "Cash", "Bee Card", "Cash", "Bee Card"]
FARES = ["youth_bee_card", "youth_cash", "adult_bee_card", "adult_cash", "community_connect_bee_card"]
CASH = ["youth_cash", "adult_cash", "community_connect_cash"]


def normalized(value):
    decomposed = unicodedata.normalize("NFD", value.casefold().replace("–", "-"))
    return " ".join("".join(c for c in decomposed if not unicodedata.combining(c)).split())


def cells(table):
    if re.search(r"<th\b", table):
        raise ValueError("unexpected fare header")
    return [[text(td) for td in elements("td", tr)] for tr in elements("tr", table)]


def fares(table, journey=None):
    rows = cells(table)
    cash = journey and normalized(journey) == "patea - hawera (one way)"
    spans = ['rowspan="2"'] + ([] if cash else ['colspan="2"'] * 2)
    if (rows[:2] != [HEADINGS, ["Cash only"] * 3 if cash else CARDS]
            or re.findall(r'(?:row|col)span="\d+"', table) != spans):
        raise ValueError("fare type or columns changed")
    if (journey and len(rows) != 3) or (not journey and [r[0] for r in rows[2:]] != ZONES):
        raise ValueError("missing or unexpected fare rows")
    fields = CASH if cash else FARES
    for zones, *prices in rows[2:]:
        if (zones not in ZONES or len(prices) != len(fields)
                or any(not re.fullmatch(r"\$\d+\.\d{2}", v) for v in prices)):
            raise ValueError("unknown zone count or missing fare")
        yield dict(zones=zones, example=journey, cash_only=bool(cash), **dict(zip(fields, prices)))


def conditions(page):
    rules = {}
    for heading, paragraph in re.findall(r"<h4\b[^>]*>(.*?)</h4>\s*<p>(.*?)</p>", page, re.S):
        rules[text(heading)] = text(paragraph)
    keys = ("Infant concession", "Youth concession", "WITT student", "Health New Zealand",
            "Community Connect", "SuperGold")
    if (len(rules) != len(keys) or any(not h.startswith(k) or not rules[h] for h, k in zip(rules, keys))
            or "<p>Bookings are required. Please call:</p>" not in page
            or "Community Connect and SuperGold Card concessions must be loaded onto a registered Bee Card prior to travel" not in text(page)):
        raise ValueError("changed concession conditions")
    hospital = list(rules)[3]
    rules[hospital] += " Bookings are required."
    faq, = re.findall(r'<accordion-item\b[^>]*title="Does the Community Connect concession apply to cash fares\?\s*"'
                      r'[^>]*>(.*?)</accordion-item>', page, re.S)
    if not all(word in text(faq) for word in ("registered Bee Card", "103", "cash-only", "Community Services Card")):
        raise ValueError("route 103 exception changed")
    rules["Community Connect on cash fares?"] = text(faq)
    return rules


def parse(page, zone, example):
    if "</html>" not in page or "pagination" in page:
        raise ValueError("truncated or paginated fare page")
    empty_page.no_next_page(page)
    before, _, after = page.partition("Example bus journeys")
    section, _, faq = after.partition("Concessions")
    main_table, = elements("table", before)
    standard = list(fares(main_table))
    crosscheck, = elements("table", faq)
    expected = [[r["zones"], r["adult_bee_card"], r["adult_cash"], r["community_connect_bee_card"]]
                for r in standard]
    if cells(crosscheck) != [["Zones Travelled", "Bee Card", "Cash", "Community Connect"], *expected]:
        raise ValueError("FAQ and zone fares disagree")
    examples = []
    items = re.findall(r'<accordion-item\b[^>]*title="([^"]+)"[^>]*>(.*?)</accordion-item>', section, re.S)
    if len(items) != EXAMPLE_COUNT or len(elements("table", section)) != EXAMPLE_COUNT:
        raise ValueError("incomplete example journeys")
    for title, body in items:
        label = text(title)
        table, = elements("table", body)
        row, = fares(table, label)
        if not re.fullmatch(r".+ - .+ \(one way\)", normalized(label)):
            raise ValueError("changed example journey")
        if not row["cash_only"] and any(row[key] != standard[int(row["zones"]) - 1][key] for key in FARES):
            raise ValueError("example differs from zone fare")
        examples.append(row)
    if len({normalized(r["example"]) for r in examples}) != EXAMPLE_COUNT or sum(r["cash_only"] for r in examples) != 1:
        raise ValueError("missing Pātea exception or duplicate journeys")
    rules = conditions(page)
    rows = standard + examples
    matches = [r for r in rows if (not zone or r["zones"] == zone) and
               (example is None or (r["example"] and plain(example) in plain(r["example"])))]
    if not matches:
        raise InputError("No matching published example. Fare unknown")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    meta.update(total=len(rows), returned=len(matches), paging_complete=True, effective_date=None,
                time_zone="Pacific/Auckland", currency="NZD", concessions=rules,
                note="Effective date unknown. Youth 5–18, adult 19+. Standard Community Connect and SuperGold "
                "must be loaded on a registered Bee Card. Route 103 has separate cash-only fares.")
    return result_envelope(matches, meta)


def display(data):
    meta = data["meta"]
    print(f"Te Pahi | NZD | Pacific/Auckland | {meta['returned']} of {meta['total']} rows")
    print(meta["note"])
    for row in data["results"]:
        print(row["example"] or "Standard", f"| zones {row['zones']} |",
              "cash only" if row["cash_only"] else "Bee Card or cash")
        print(" | ".join(f"{k.replace('_', ' ')} {row[k]}" for k in FARES + ["community_connect_cash"] if k in row))
    for k, v in meta["concessions"].items():
        print(f"{k}: {v}")
    print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Taranaki Te Pahi fares", allow_abbrev=False)
    parser.add_argument("--zones", choices=ZONES)
    parser.add_argument("--example", help="text in a published one-way journey")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.example is not None and not plain(args.example):
            raise InputError("Empty example filter")
        page = nzfetch.fetch_text(SOURCE_URL, allowed_hosts={"www.tepahi.govt.nz"}, timeout=12, same_page=True)
        data = parse(page, args.zones, args.example)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({SOURCE_URL})", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        display(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
