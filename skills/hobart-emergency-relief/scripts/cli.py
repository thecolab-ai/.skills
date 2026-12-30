#!/usr/bin/env python3
"""Read Hobart City Mission's published Emergency Relief location and access details."""
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Hobart City Mission"
URL = "https://www.hobartcitymission.org.au/emergency-housing/emergencyrelief"
ZONE = "Australia/Hobart"
LICENCE = "© Hobart City Mission. Personal reference only. Commercial use requires a licence."
NOTICE = ("Undated schedule. Current service, food availability, holiday hours and next fortnightly date unknown. "
          "The food pack note refers only to the van and offices.")
TIME = r"(?<![\d:])(?:0?[1-9]|1[0-2])(?::[0-5]\d)?\s*[ap]m\b"
NEXT_PAGE = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=[\s"'])|next(?=[\s/>]))""", re.I)
DELETED = re.compile(r"<(del|s|strike|span(?=[^>]*line-through))\b[^>]*>.*?</\1>", re.I | re.S)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).replace("\u200b", "").split())


def place_text(value):
    value = re.sub(r"[.,]", " ", plain(value))
    return " ".join({"st": "street", "rd": "road"}.get(word, word) for word in value.split())


def matches(row, query):
    if plain(query) in plain(row["place"]):
        return True
    # Match the published address or venue without matching days and times.
    if row["place"].endswith("Mobile Van"):
        address = re.split(rf" from |{TIME}", row["listing"], maxsplit=1, flags=re.I)[0]
    else:
        address = row["listing"].partition(" at ")[2].split(". ")[0]
    # A house number must match in full, e.g. 2 must not match 12.
    fragment = re.escape(place_text(query))
    return bool(re.search(rf"(?<!\d){fragment}(?!\d)", place_text(address)))


def minutes(value):
    hour, _, minute = value[:-2].strip().partition(":")
    return (int(hour) % 12 + (12 if value.lower().endswith("pm") else 0)) * 60 + int(minute or 0)


def parse(page):
    if "</html>" not in page or NEXT_PAGE.search(page) or "\ufffd" in page:
        raise ValueError("Incomplete page")
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    main = DELETED.sub(" ", main)
    blocks = [text(s) for s in re.findall(r"<(?:p|h[1-6])\b[^>]*>(.*?)</(?:p|h[1-6])>", main, re.S)]
    blocks = [b for b in blocks if b]
    if blocks[0:1] != ["Emergency Relief"] or blocks.count("Locations") != 1:
        raise ValueError("Unrecognised location section")
    faq_start = blocks.index("Frequently asked questions")
    info = blocks[blocks.index("Locations") + 1:faq_start]
    contact, = [b for b in blocks if b.startswith("For more information about obtaining emergency assistance")]
    if not re.search(r"\(03\) \d{4} \d{4}", contact):
        raise ValueError("Unverified contact details")
    faq = {}
    question = None
    for block in blocks[faq_start + 1:blocks.index(contact)]:
        if block.endswith("?"):
            question = block
        elif question:
            faq[question] = (faq.get(question, "") + " " + block).strip()
    contact_note = next((b for b in blocks[blocks.index(contact) + 1:] if b.startswith("Due to high demand")), None)

    fixed = ["Hobart Office", "Moonah Office", "Oatlands"]
    van_heading = "Huonville & Sorell - Mobile Van"
    labels = fixed + [van_heading]
    if info[:1] != fixed[:1] or [b for b in info if b in labels] != labels:
        raise ValueError("Location list changed")
    entries = {}
    for i, label in enumerate(fixed):
        listing = info[info.index(label) + 1:info.index(labels[i + 1])]
        if len(listing) > 1:
            raise ValueError("Ambiguous location listing")
        entries[label] = listing[0] if listing else ""

    van = info[info.index(van_heading) + 1:]
    if (len(van) < 2 or "food van" not in van[0]
            or "emergency food packs" not in van[-1] or "food van or offices" not in van[-1]):
        raise ValueError("Changed van or office access information")
    section = main.split("food van", 1)[-1].split("emergency food packs", 1)[0]
    stop_list, = re.findall(r"<ul\b[^>]*>(.*?)</ul>", section, re.S)
    item_pattern = r"<li\b[^>]*>(.*?)</li>"
    stops = [text(item) for item in re.findall(item_pattern, stop_list, re.S)]
    if (stops != van[1:-1] or len(stops) != stop_list.count("<li")
            or re.sub(item_pattern, "", stop_list, flags=re.S).strip()):
        raise ValueError("Unverified van list")
    places = ("Huonville", "Sorell")
    for stop in stops:
        place, = [p for p in places if p in stop]
        label = place + " - Mobile Van"
        if label in entries:
            raise ValueError("Duplicate van stop")
        entries[label] = stop

    rows, skipped = [], []
    for label in fixed + [p + " - Mobile Van" for p in places]:
        listing = entries.get(label, "")
        # A lunch break alone must not pass for office hours.
        schedule = re.split(r"\b(?:closed|lunch)\b", listing, maxsplit=1, flags=re.I)[0]
        interval = re.search(rf"({TIME})\s*(?:to|[-–—])\s*({TIME})", schedule, re.I)
        if not interval or minutes(interval[1]) >= minutes(interval[2]):
            skipped.append(label)
        else:
            rows.append(dict(place=label, listing=listing))
    if not rows:
        raise ValueError("No verifiable location times")
    details = dict(listed=len(entries), mobile_service=van[0], food_pack_access=van[-1],
                   contact=contact, faq=faq, contact_note=contact_note, skipped=skipped)
    return rows, details


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--place", help="Location label, venue or street, e.g. Moonah, van or Barrack St")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.place is not None and not place_text(args.place):
            raise InputError("Supply a nonblank place")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.hobartcitymission.org.au"},
                                             timeout=15, max_bytes=3_000_000, expect_json=False)
        if final != URL:
            raise ValueError("Unexpected relief page redirect")
        rows, details = parse(body.decode())
        skipped = details["skipped"]
        if args.place:
            rows = [r for r in rows if matches(r, args.place)]
        if not rows:
            if skipped:
                raise ValueError("Cannot verify a match. Missing or unreadable: " + ", ".join(skipped))
            raise InputError("No matching location. Omit --place to see the published list.")
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=None)
        meta.update(timezone=ZONE, returned=len(rows), paging_complete=True, schedule_date=None,
                    warning=NOTICE, partial=bool(skipped), skipped_count=len(skipped), **details)
        if skipped:
            meta["warning"] += f" Skipped {len(skipped)} unverified listings: " + ", ".join(skipped)
            if meta["listed"] == 3:
                meta["warning"] += ". Mobile van stops are unknown."
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"Fetch failed: {exc}", exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Unverified relief page: {exc}"
    else:
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(OWNER, ZONE, f"{len(rows)} of {meta['listed']}", sep=" | ")
            for row in rows:
                print(row["place"], row["listing"], sep=" | ")
            print(meta["mobile_service"], meta["food_pack_access"], sep="\n")
            for question, answer in meta["faq"].items():
                print(question, answer)
            print(meta["contact"])
            if meta["contact_note"]:
                print(meta["contact_note"])
            print(meta["warning"], LICENCE, sep="\n")
            print(URL, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
