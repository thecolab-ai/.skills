#!/usr/bin/env python3
"""Read the FreshChoice NZ branch directory for personal use."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://store.freshchoice.co.nz/change"
OWNER = "Wholesale Distributors Limited"
TERMS = "Personal use only. Other reuse requires written consent."
WARNING = ("Undated store labels. The date meant by 'today' is unconfirmed. "
           "Live status, holiday changes and delivery eligibility unknown.")
TIME = r"(?:[1-9]|1[0-2]):[0-5]\d [ap]m"
CARD = '<div class="StoreCard StoreCard--WithStoreAttributes">'


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(text).split())


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c))


def optional(pattern, text):
    matches = re.findall(pattern, text)
    if len(matches) > 1:
        raise ValueError("Repeated branch field")
    return (clean(matches[0]) or None) if matches else None


def branch(card):
    head, sep, links = card.partition('<div class="StoreCard__CallToActions">')
    name = optional(r'<span class="StoreCard__Name">([^<]+)</span>', head)
    if not name or not sep:
        raise ValueError("Missing branch name or actions")
    details = head.partition('<span class="StoreCard__Details">')[2].strip()
    if not details.endswith("</span>"):
        raise ValueError("Missing branch details")
    details = details.removesuffix("</span>").strip()
    note_pattern = r'<span class="StoreLink__Tagline StoreLink__Tagline--Address">([^<]*)</span>'
    note = optional(note_pattern, details)
    details = re.sub(note_pattern, "", details)
    lines = [clean(line) for line in details.split("<br>") if clean(line)]
    hours = None
    if lines and lines[0].startswith("<strong>"):
        label = re.fullmatch(r"<strong>([^<]+)</strong>", lines.pop(0))
        if not label or not re.fullmatch(f"Open today {TIME} - {TIME}|Closed today", label[1], re.I):
            raise ValueError("Unexpected hours label")
        hours = label[1]
    if len(lines) < 2 or any("<" in line or "today" in line.casefold() for line in lines):
        raise ValueError("Missing or unexpected address")
    phone = optional(r'href="tel:([^"]*)"', links)
    catalogue = optional(r'href="([^"]+)">Catalogue</a>', links)
    if phone and not re.fullmatch(r"[0-9 -]{8,18}", phone):
        raise ValueError("Unknown phone format")
    if catalogue and not re.fullmatch(r"https://[a-z0-9-]+\.store\.freshchoice\.co\.nz/catalogues", catalogue):
        raise ValueError("Unexpected catalogue URL")
    return dict(name=name, address=", ".join(lines), hours_label=hours, phone=phone,
                service_note=note, catalogue_url=catalogue)


def parse(data):
    data = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", data, flags=re.S | re.I)
    section, end, _ = data.partition('<div class="StoreCards_List">')[2].partition(
        '<ul class="TurboStoreChooser__SearchFilter TurboStoreChooser__SearchFilter--Center">')
    cards = section.split(CARD)[1:]
    if (not end or "</html>" not in data or "\ufffd" in data or not cards
            or re.search(r'rel="next"|>Load more<|>Next page<', data, re.I)
            or any(data.count("StoreCard__" + field) != len(cards)
                   for field in ("Name", "Details", "CallToActions"))):
        raise ValueError("Incomplete or changed FreshChoice directory")
    rows = [branch(card) for card in cards]
    if len({r["name"] for r in rows}) != len(rows):
        raise ValueError("Duplicate store name")
    return rows


def fetch():
    return parse(nzfetch.fetch_text(SOURCE, timeout=12, max_bytes=2_000_000,
                                    allowed_hosts={"store.freshchoice.co.nz"}))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("place", help="branch name, address or postcode substring")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(SOURCE, OWNER, licence=TERMS)

    try:
        args = parser.parse_args(argv)
        term = fold(args.place.strip())
        if not any(c.isalnum() for c in term):
            raise InputError("Supply a store name or place")
        stores = fetch()
        rows = [s for s in stores if term in fold(s["name"]) or term in fold(s["address"])]
        if not rows:
            raise InputError("No matching FreshChoice listing")
        result = result_envelope(rows, dict(meta(), total=len(rows), directory_count=len(stores),
                                            paging_complete=True, time_zone="Pacific/Auckland",
                                            update_date=None, warning=WARNING))
    except InputError as exc:
        result = error_envelope(2, str(exc), meta())
    except nzfetch.Blocked as exc:
        result = error_envelope(4, f"Blocked: {exc}", meta(), retry_after=getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        result = error_envelope(5, f"Network error: {exc}", meta())
    except ValueError as exc:
        result = error_envelope(6, str(exc), meta())
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], SOURCE, file=sys.stderr)
    else:
        print(f"{len(rows)} of {len(stores)} listed branches (complete page, Pacific/Auckland)")
        for row in rows:
            print(row["name"], row["address"], row["phone"] or "phone unknown", sep=" — ")
            print(row["hours_label"] or "hours unknown", row["service_note"] or "services unknown", sep=" — ")
            print("Catalogue", row["catalogue_url"] or "unknown")
        print(WARNING)
        print(SOURCE, "retrieved", result["meta"]["retrieved_at"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
