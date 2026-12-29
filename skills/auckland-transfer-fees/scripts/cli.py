#!/usr/bin/env python3
"""Read Enviro NZ's Auckland transfer station price tables, exclusions and notes."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html
from nztime import NZ

ROOT = "https://environz.co.nz/facilities"
OWNER = "Enviro NZ Services Ltd"
LICENCE = "© Enviro NZ Services Ltd. No open licence identified."
# Slug prefix, counts of refuse bands, green bands, other services and notes.
SITES = {"patiki": ("patiki-road", 4, 4, 5, 7), "constellation": ("constellation-drive", 4, 4, 5, 7),
         "wiri": ("wiri", 7, 6, 4, 7), "pukekohe": ("pukekohe", 7, 7, 4, 8)}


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


def station(value):
    key = plain(value)
    return {"patiki road": "patiki", "constellation drive": "constellation"}.get(key, key)


def clean(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError
    return " ".join(value.split())


def dollars(raw, other=False):
    # Next.js escapes a leading dollar with a second dollar in the page data.
    price = clean(raw).removeprefix("$")
    unit = r" (?:per tonne|each(?: \(Max of \d+ items\))?|per weigh)" if other else ""
    if not re.fullmatch(r"\$(?:\d+|\d{1,3}(?:,\d{3})+)\.\d{2}" + unit, price):
        raise ValueError
    return price


def bullets(blocks, expected):
    lines = []
    for block in blocks:
        if block.get("type") == "ul":
            for item in block["children"]:
                if item["type"] != "li":
                    raise ValueError
                lines.append(clean("".join(part["text"] for part in item["children"])))
        elif any(part["text"].strip() for part in block["children"]):
            raise ValueError
    if len(set(lines)) != expected or len(lines) != expected:
        raise ValueError
    return lines


def price_data(page, site):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "</html>" not in page or re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I):
        raise ValueError
    heading, = re.findall(r"<title[^>]*>(.*?)</title>", page)
    if site not in plain(heading):
        raise ValueError
    # Public page data may split mid-value across script elements. Never execute it.
    chunks = re.findall(r"<script>self\.__next_f\.push\((\[1,.*?\])\)</script>", page, re.S)
    data = "".join(json.loads(chunk)[1] for chunk in chunks)
    slug = SITES[site][0] + "-resource-recovery-centre"
    _, tail = data.split('"slug":"' + slug + '",')
    section = tail.split('"slug":', 1)[0]
    name, = re.findall(r'"siteName":"([^"]+)","siteType":"resource-recovery-centre"', section)
    if site not in plain(name):
        raise ValueError
    _, body = section.split('"resourceRecoveryContent":')
    pricing, _ = json.JSONDecoder().raw_decode(body)
    addresses = re.findall(r'"address":("(?:[^"\\]|\\.)*")', section)
    address = json.loads(addresses[0]) if len(addresses) == 1 else None
    return clean(name), pricing, address


def duplicate_labels(lines, field):
    # Count before validating amounts. A broken price still makes the other quote ambiguous.
    counts = Counter(plain(line[field]) for line in lines
                     if isinstance(line, dict) and isinstance(line.get(field), str))
    return {key for key, count in counts.items() if count > 1}


def valid_band(band, per_tonne):
    text = band.casefold()
    if "kg" not in text or ("per tonne" in text) != per_tonne:
        return False
    if not re.search(r"\d\s*kgs?\b", text):
        return False
    bounds = re.search(r"(\d+)\s*(?:kgs?\s*)?(?:[-–—]|to)\s*(\d+)\s*kgs?\b", text)
    return not bounds or int(bounds[1]) <= int(bounds[2])


def parse(page, site, today):
    page = visible_html(page, keep_scripts=True)
    _, refuse, green, others, notes = SITES[site]
    name, p, address = price_data(page, site)
    if set(p) != {"pricingEffective", "regularPricing", "otherServices", "addNotes", "notes",
                  "addExclusions", "exclusions"} or p["addNotes"] is not True or p["addExclusions"] is not True:
        raise ValueError
    label = clean(p["pricingEffective"])
    stamp = datetime.strptime(re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", label), "%d %B %Y").date()
    if stamp > today:
        raise ValueError
    exclusions = bullets(p["exclusions"], 5)
    conditions = bullets(p["notes"], notes)
    if not any("gst inclusive" in line.casefold() for line in conditions):
        raise ValueError
    rows, skipped = [], []
    for group, kind, expected in zip(p["regularPricing"], ("Refuse", "Green"), (refuse, green), strict=True):
        title = clean(group["wasteType"])
        lines = group["pricingLines"]
        if title != f"{kind} from {label}" or not isinstance(lines, list) or len(lines) != expected:
            raise ValueError
        duplicates = duplicate_labels(lines, "weightToAndFrom")
        start = len(rows)
        for i, line in enumerate(lines):
            band = None
            try:
                band = clean(line["weightToAndFrom"])
                if plain(band) in duplicates:
                    skipped.append(dict(item=title, band=band, row=i + 1, reason="Duplicate charge label"))
                    continue
                if not valid_band(band, i == expected - 1):
                    raise ValueError
                amount = dollars(line["price"])
            except (KeyError, TypeError, ValueError):
                skipped.append(dict(item=title, band=band, row=i + 1, reason="Invalid band or price"))
                continue
            rows.append(dict(item=title, band=band, price=amount, minimum_note=None))
        if len(rows) == start:
            raise ValueError("Unreadable fee table")
    if not isinstance(p["otherServices"], list) or len(p["otherServices"]) != others:
        raise ValueError
    duplicates = duplicate_labels(p["otherServices"], "wasteType")
    start = len(rows)
    for i, line in enumerate(p["otherServices"], 1):
        title = None
        try:
            title = clean(line["wasteType"])
            if plain(title) in duplicates:
                skipped.append(dict(item=title, band=None, row=i, reason="Duplicate charge label"))
                continue
            amount = dollars(line["pricePerTonne"], other=True)
            note = line["minChargeDescription"]
            if not isinstance(note, str) or "\ufffd" in note or ("per tonne" in amount and not note.strip()):
                raise ValueError
            if " from " in title and not title.endswith(" from " + label):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            skipped.append(dict(item=title or "Other services", row=i, reason="Invalid service, price or minimum"))
            continue
        rows.append(dict(item=title, band=None, price=amount, minimum_note=note.strip() or None))
    if len(rows) == start:
        raise ValueError("Unreadable fee table")
    details = dict(station=name, effective=label, latest_data=stamp.isoformat(), currency="NZD",
                   timezone="Pacific/Auckland", exclusions=exclusions, notes=conditions,
                   listed=len(rows) + len(skipped), paging_complete=True, address=address,
                   partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                   warning="Listed GST-inclusive charges. Missing minimums and current acceptance are unknown.")
    if (today - stamp).days > 365:
        details["warning"] += " Schedule over a year old. Current prices unknown."
    return rows, details


def check_url(url, final):
    expected, actual = urlsplit(url), urlsplit(final)
    query = parse_qs(actual.query, keep_blank_values=True, strict_parsing=True)
    if (actual.scheme != expected.scheme or actual.netloc.lower() != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or query != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or search")


def fetch_text(url):
    data, _, final = nzfetch.fetch_bytes(url, timeout=18, allowed_hosts={"environz.co.nz"}, max_bytes=2_000_000)
    check_url(url, final)
    return data.decode("utf-8-sig")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("site", choices=SITES, type=station)
    parser.add_argument("item", nargs="?", help="part of the waste or service heading")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        term = plain(args.item).strip()
        if term in {"green waste", "greenwaste"}:
            term = "green"
        if args.item is not None and not any(c.isalnum() for c in term):
            raise InputError("Supply part of a waste type or omit the filter.")
        url += "/" + SITES[args.site][0] + "-resource-recovery-centre?filter=resource-recovery-centre"
        page = fetch_text(url)
        rows, details = parse(page, args.site, datetime.now(NZ).date())
        hits = [r for r in rows if term in plain(r["item"])]
        if not hits and details["partial"]:
            raise ValueError("Unreadable fees may match")
        if not hits:
            raise InputError("No matching fee heading. Check the station and spelling. Unlisted prices are unknown.")
        meta = provenance(url, OWNER, licence=LICENCE)
        return result_envelope(hits, dict(meta, **details, total=len(hits)))
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.Blocked as exc:
        return error_envelope(4, "Access refused or rate limited.", provenance(url, OWNER), retry_after=exc.retry_after)
    except (nzfetch.UnexpectedReply, TypeError, KeyError, ValueError, IndexError, AttributeError, RecursionError):
        return error_envelope(6, "Enviro NZ price page changed or incomplete. Fees unknown.", provenance(url, OWNER))
    except nzfetch.FetchError:
        return error_envelope(5, "Enviro NZ unavailable. Try later.", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    error = data.get("error")
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(meta["station"], "effective", meta["effective"], meta["timezone"], meta["currency"])
        if meta["address"]:
            print(meta["address"])
        print(meta["total"], "matches of", meta["listed"], "charges.", meta["warning"])
        if meta["partial"]:
            print("Partial schedule. Skipped", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            print(" | ".join(v for v in row.values() if v))
        print("Exclusions", *meta["exclusions"], "Notes", *meta["notes"], sep="\n")
        print(meta["source_url"], meta["licence"], "retrieved", meta["retrieved_at"])
    return error["code"] if error else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
