#!/usr/bin/env python3
"""Search ACT Domestic Animal Services dog adoption listings."""
import html
import unicodedata
import argparse
from datetime import datetime, timedelta
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import page_generated_comment, visible_html

# rel can contain several space-separated tokens. Some pagers only number their links.
PAGING = re.compile(r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next\b|[?&](?:amp;)?page=\d+\b|>\s*Next\s*</a>""", re.I)

URL = "https://www.cityservices.act.gov.au/pets-and-wildlife/dogs/adopt"
PROFILES = URL.rsplit("/", 1)[0] + "/dogs-for-adoption/"
OWNER = "ACT Government, Domestic Animal Services"
SIZES = ["small", "medium", "large", "extra large"]
NOTICE = ("Listed for adoption on this page only. Availability and listing dates unknown. "
          "Page generation time interpreted in Australia/Sydney, zone not specified on page.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(unescape(re.sub(r"<[^>]*>", "", text)).split())


def breed_key(text):
    # Match the cross marker as a separate word, never the x in Boxer.
    return " " + re.sub(r"\bcross\b", "x", plain(text)) + " "


def dog(card, name):
    profile, = re.findall(r'<a\b[^>]*\bhref="([^"]+)"', card)
    if not name or not re.fullmatch(re.escape(PROFILES) + r"[\w-]+", profile):
        raise ValueError("Missing name or unexpected profile")
    details, = re.findall(r"<p>(.*?)</p>", card, re.S)
    breed, age, sex, size = map(clean, re.split(r"<br\s*/?>", details, flags=re.I))
    if (not breed or not re.search(r"\b(?:years?|months?|weeks?|days?)\b", age, re.I)
            or sex.casefold() not in ("male", "female") or not size.startswith("Size:")):
        raise ValueError("Unrecognised dog details")
    size = size.removeprefix("Size:").strip()
    if size.partition("(")[0].strip().casefold() not in SIZES:
        raise ValueError("Unrecognised size")
    photos = re.findall(r"background-image:\s*url\((https://www\.cityservices\.act\.gov\.au/"
                        r"__data/assets/image/\d+/\d+/[\w.-]+\.(?:jpg|jpeg|png|webp))\)", card, re.I)
    return dict(name=name, breed=breed, age=age, sex=sex, size=size, profile=profile,
                photo_url=photos[0] if len(photos) == 1 else None)


def parse(page, now):
    page = visible_html(page, markers={"comment": page_generated_comment})
    if ("Dogs available to adopt</h1>" not in page or "</html>" not in page or
            PAGING.search(page)):
        raise ValueError("Changed, paged or truncated adoption page")
    stamp, = re.findall(r"Page generated: ([^\r\n]+)", page)
    generated = datetime.strptime(stamp.strip(), "%d %B %Y %H:%M:%S")
    if generated > now + timedelta(minutes=10):
        raise ValueError("Page generation time is in the future")
    warning = ("Page generated over a day ago. " if now - generated > timedelta(days=1) else "") + NOTICE
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    count, = re.findall(r'<span class="dog-result-count">(\d+)</span>', page)
    section, = re.findall(r'<div class="row dog-result-container">(.*?)<h2>How to adopt</h2>', page, re.S)
    cards = re.split(r'<div class="column-div\b[^"]*">', section)[1:]
    if len(cards) != int(count) or section.count("/dogs-for-adoption/") > len(cards):
        raise ValueError("Missing or incomplete dog listings")
    if not cards:
        if not re.fullmatch(r"(?:\s*</div>)*\s*", section):
            raise ValueError("Unexpected content in zero-count dog listing")
        warning += " No dogs listed. Confirm availability with Domestic Animal Services."
    rows, skipped, seen = [], [], set()
    for i, card in enumerate(cards, 1):
        card, closing, _ = card.partition("</a>")
        heading = re.search(r"<h2>(.*?)</h2>", card, re.S)
        name = clean(heading[1]) if heading else ""
        try:
            if not closing:
                raise ValueError("Incomplete dog profile")
            row = dog(card, name)
            if row["profile"] in seen:
                raise ValueError("Duplicate profile")
        except ValueError as exc:
            skipped.append(dict(position=i, name=name or None, reason=str(exc)))
            continue
        seen.add(row["profile"])
        rows.append(row)
    if not rows and skipped:
        raise ValueError("No verifiable dog profiles")
    return rows, dict(total=len(cards), generated_local=generated.isoformat(), latest_data=None,
                      warning=warning, paging_complete=True, partial=bool(skipped),
                      skipped_count=len(skipped), skipped=skipped)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="Name or breed fragment")
    parser.add_argument("--size", type=plain, choices=SIZES)
    parser.add_argument("--sex", type=plain, choices=["male", "female"])
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.query)
        if args.query is not None and not term:
            raise Invalid("Supply non-blank search text")
        zone = ZoneInfo("Australia/Sydney")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=["www.cityservices.act.gov.au"], timeout=12, max_bytes=1_000_000)
        expected, actual = urlsplit(URL), urlsplit(final)
        if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.query
                or actual.path.removesuffix("/") != expected.path.removesuffix("/")):
            raise ValueError("Unexpected redirect away from the requested source")
        page = body.decode("utf-8")
        rows, info = parse(page, datetime.now(zone).replace(tzinfo=None))
        matches = [r for r in rows if (not args.sex or args.sex == r["sex"].casefold())
                   and (not args.size or args.size == r["size"].partition("(")[0].strip().casefold())
                   and (term in plain(r["name"]) or term in plain(r["breed"])
                        or breed_key(term) in breed_key(r["breed"]))]
        meta = dict(provenance(URL, OWNER, licence="ACT Government copyright, restricted reuse"),
                    returned=len(matches), **info)
        if rows and not matches:
            if info["partial"]:
                return error_envelope(6, "No verified match in partial listing", meta)
            return error_envelope(2, "No matching dog listed on this page", meta)
        return result_envelope(matches, meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Install system IANA time zone data for Australia/Sydney", provenance(URL, OWNER))
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify ACT dog listings ({exc})", provenance(URL, OWNER))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], file=sys.stderr)
    else:
        print(f"{m['returned']} of {m['total']} dogs | page generated {m['generated_local']}")
        print(m["warning"])
        if m["partial"]:
            print("Partial results. Skipped", m["skipped_count"], m["skipped"])
        for row in doc["results"]:
            print(row["name"], row["breed"], row["age"], row["sex"], row["size"], row["profile"], sep=" | ")
            if row["photo_url"]:
                print("Photo", row["photo_url"])
        print(OWNER, URL, "retrieved", m["retrieved_at"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
