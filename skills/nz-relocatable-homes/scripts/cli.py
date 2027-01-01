#!/usr/bin/env python3
"""Read Waikato Building Relocators' advertised houses for removal."""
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

OWNER = "Waikato Building Relocators"
HOST = "www.waikatobr.co.nz"
BASE = f"https://{HOST}/buy-a-home/"
LICENCE = "No open licence found. Check permission for reuse."
NOTE = ("NZD asking prices only. Undated page. Availability, GST treatment, linked listing "
        "status and specific package inclusions unknown. No land or delivered total inferred.")
OPEN = "Our Current Homes For Sale</strong></h2>"
HEADING = '<h2 class="heading">'
END = HEADING + "How buying a relocatable home works</h2>"
DETAIL = re.compile(
    r"(?P<label>Asking Price(?: From)? \$(?P<amount>[1-9]\d{0,2}(?:,\d{3})+)) Property Details "
    r"(?P<bedrooms>[1-9]\d*(?:-[1-9]\d*)?) Bedrooms? "
    r"(?P<bathrooms>[1-9]\d*) Bathrooms? "
    r"(?P<area_sqm>[1-9]\d*(?:-[1-9]\d*)?) SQM(?: View item)* Learn More"
)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def visible(source):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", source)).split())


def listing(card):
    if card.count('class="property-details"') != 1 or card.count("Asking Price") != 1:
        raise ValueError("Inconsistent property details.")
    title, rest = card.split("</h2>")
    title = visible(title)
    match = DETAIL.fullmatch(visible(rest.split("Learn More</a>")[0]) + " Learn More")
    price_link, = re.findall(r'href="([^"]+)"><strong>Asking Price', rest)
    link, = re.findall(r'href="([^"]+)"[^>]*>Learn More</a>', rest)
    if (not title or not match or link.rstrip("/") != price_link.rstrip("/")
            or re.search(r"\b(sold|withdrawn|under offer|conditional)\b", visible(card), re.I)):
        raise ValueError("Incomplete, changed or unavailable listing.")
    if re.fullmatch(r"/[a-z0-9-]+/", link):
        link = f"https://{HOST}{link}"
    elif not re.fullmatch(r"https://www\.trademe\.co\.nz/a/property/residential/sale/(?:[a-z0-9-]+/)+listing/\d+", link):
        raise ValueError("Unrecognised listing link.")
    for value in (match["bedrooms"], match["area_sqm"]):
        ends = list(map(int, value.split("-")))
        if ends[-1] < ends[0]:
            raise ValueError("Reversed range.")
    return dict(title=title, price_label=match["label"], price_nzd=int(match["amount"].replace(",", "")),
                from_price=" From " in match["label"], bedrooms=match["bedrooms"],
                bathrooms=int(match["bathrooms"]), area_sqm=match["area_sqm"], listing_url=link)


def parse(page):
    if (not page.rstrip().endswith("</html>") or "\ufffd" in page
            or re.search(r'rel=["\x27]next|[?&]page=|Load more', page, re.I)):
        raise ValueError("Incomplete or paged stock page.")
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    _, body = page.split(OPEN)
    body, tail = body.split(END)
    _, *cards = body.split(HEADING)
    size = len(cards)
    if not size or size != body.count("<h2") or any(
            page.count(marker) > size for marker in ("Asking Price", 'class="property-details"', "Learn More</a>")):
        raise ValueError("No verifiable listings or inconsistent card counts.")
    # The gallery caption follows the last Learn More link, outside the listings.
    caption = "Sold and on the road: two relocatable homes leaving for their new sections."
    if caption in cards[-1].split("Learn More</a>")[-1]:
        cards[-1] = "".join(cards[-1].rsplit(caption, 1))
    quote, = re.findall(r"Transport, [^.]+ quoted separately [^.]+\.", visible(tail))
    rows, skipped, by_url = [], [], {}
    for i, card in enumerate(cards, 1):
        try:
            row = listing(card)
            by_url.setdefault(row["listing_url"], []).append((i, row))
        except ValueError:
            title = visible(card.partition("</h2>")[0])[:120]
            skipped.append(f"card {i} ({title or 'untitled'})")
    for copies in by_url.values():
        first = copies[0][1]
        if all(row == first for _, row in copies):
            rows.append(first)
            copies = copies[1:]
        for i, row in copies:
            skipped.append(f"card {i} ({row['title']})")
    return rows, quote, skipped


def matches(row, args):
    beds = list(map(int, row["bedrooms"].split("-")))
    return ((not args.title or plain(args.title) in plain(row["title"]))
            and (args.bedrooms is None or beds[0] <= args.bedrooms <= beds[-1])
            and (args.bathrooms is None or row["bathrooms"] == args.bathrooms)
            and (args.max_price is None or row["price_nzd"] <= args.max_price))


def run(argv):
    meta = provenance(BASE, OWNER, licence=LICENCE)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--title", help="case-insensitive title fragment")
        parser.add_argument("--json", action="store_true")
        parser.add_argument("--bedrooms", type=int, help="bedroom count within the listed range")
        parser.add_argument("--bathrooms", type=int, help="exact bathroom count")
        parser.add_argument("--max-price", type=int, help="maximum listed asking or starting price in NZD")
        args = parser.parse_args(argv)
        if args.title is not None and not plain(args.title):
            raise Invalid("Supply a title fragment or omit --title.")
        if any(v is not None and v < 1 for v in (args.bedrooms, args.bathrooms, args.max_price)):
            raise Invalid("Room counts and maximum price must be positive integers.")
        raw, _, final = nzfetch.fetch_bytes(BASE, allowed_hosts={HOST}, timeout=15, max_bytes=700_000)
        if final.removesuffix("/") != BASE.removesuffix("/"):
            raise ValueError("Redirect changed the requested page")
        page = raw.decode("utf-8")
        rows, quote, skipped = parse(page)
        selected = [r for r in rows if matches(r, args)]
        meta = provenance(BASE, OWNER, licence=LICENCE)
        meta.update(note=NOTE,
                    general_quote_terms=quote, total=len(rows) + len(skipped), returned=len(selected),
                    skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                    paging_complete=True, independent_total=None)
        if any(r["from_price"] for r in selected):
            meta["note"] += " A starting price may cover only one size in the advertised range."
        if not selected:
            if skipped:
                raise ValueError("Cannot establish a match on an incomplete stock page.")
            raise Invalid("No matching listing on this stock page. Availability unknown.")
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Could not verify removal stock: {exc}", meta)


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
        return error["code"] if error else 0
    if out["meta"].get("partial"):
        print("Partial. Skipped", out["meta"]["skipped_count"], *out["meta"]["skipped"], file=sys.stderr)
    if error:
        print(error["message"], file=sys.stderr)
    else:
        print(OWNER, BASE, LICENCE)
        print("{returned}/{total} cards on one page | retrieved {retrieved_at}".format(**out["meta"]))
        print(out["meta"]["note"], out["meta"]["general_quote_terms"])
        for row in out["results"]:
            print(("{title} | {price_label} | {bedrooms} beds, {bathrooms} baths | "
                   "{area_sqm} m² | {listing_url}").format(**row))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
