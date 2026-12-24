#!/usr/bin/env python3
"""Read one page of Property Brokers residential rental adverts."""
import argparse
import unicodedata
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote, unquote

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Property Brokers"
SITE = "https://www.propertybrokers.co.nz"
BASE = SITE + "/property/residential/rent"
REGIONS = ("waikato hawkes-bay bay-of-plenty wairarapa otago canterbury southland gisborne "
           "west-coast auckland wellington taranaki northland marlborough manawatu-whanganui "
           "central-otago central-ni coromandel nelson-&-tasman").split()
NOTE = ("NZD per week. Listing dates and availability unknown. Addresses may be shortened. "
        "Missing features are unknown. Personal, non-commercial use only unless authorised.")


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


def parse_card(card):
    links = re.findall(r'<a href="(/rental/[^"<>]+)">\s*<address[^>]*>([^<>]+)</address>', card)
    rents = re.findall(r'<span class="[^"]*\bstdPriceFont">\$([1-9]\d{0,2}(?:,\d{3})*|[1-9]\d*) Per Week</span>', card)
    if len(links) != 1 or len(rents) != 1:
        raise ValueError("Unrecognised address link or weekly rent.")
    path, address = links[0]
    address = html.unescape(address).strip()
    path = unquote(html.unescape(path), errors="strict")
    if (not address or not re.fullmatch(r"/rental/[\w-]+(?:/[\w.-]+)+", path)
            or any(part in {".", ".."} for part in path.split("/"))):
        raise ValueError("Invalid address or link.")
    if card.count("listing-attribute-flex-row") != 1:
        raise ValueError("Missing or repeated feature section.")
    features = card.split("listing-attribute-flex-row")[1]
    matches = re.findall(r'<p[^>]*>([0-9]+)</p>\s*<img [^>]*alt="([^"]+)"', features)
    counts = dict(bedrooms=None, bathrooms=None, garages=None)
    if not matches or len(matches) != features.count("<img") or len(matches) != features.count("<p "):
        raise ValueError("Incomplete listing features.")
    for value, label in matches:
        field = label.lower()
        if field not in counts or counts[field] is not None:
            raise ValueError("Unknown or duplicate feature.")
        counts[field] = int(value)
    return dict(display_address=address, shortened=address.endswith(("...", "…")),
                weekly_rent_nzd=int(rents[0].replace(",", "")), url=SITE + quote(path), **counts)


def parse(source, region, page):
    titles = re.findall(r'<title>Residential Houses and Properties for Rent(.*?) - Property Brokers</title>', source)
    if len(titles) != 1 or not source.rstrip().endswith("</html>"):
        raise ValueError("Incomplete page or unexpected rental title.")
    suffix = f" - Page {page}" if page > 1 else ""
    title = html.unescape(titles[0])
    location = plain(title.removesuffix(suffix).replace("/", "-"))
    if not title.endswith(suffix) or location != plain("-in-" + region if region else ""):
        raise ValueError("Requested region or page was not returned.")
    if region and source.count("alert-warning") == 1:
        name = title.removesuffix(suffix).removeprefix(" in ")
        banner = (f'<p class="alert alert-warning">Sorry. There are no properties found in {name}. '
                  'Showing results for Rent.</p>')
        if banner in html.unescape(source):
            # The national list below the banner has its own next pages and form messages, so
            # check the notice and what precedes the cards. Damage anywhere still counts.
            if f"Sorry. There are no properties found in {name}. Showing results" not in empty_page.visible(source):
                raise ValueError("The no-listings notice is not visible.")
            empty_page.whole(source)
            empty_page.no_failure(source.split("alert-warning", 1)[1].split("<article", 1)[0])
            return [], 0, True, [], []
    if re.search(r"alert-warning|no properties found|showing results for", source, re.I):
        raise ValueError("Site warning or fallback results. Cannot verify listings for this selection.")
    ranges = set(re.findall(r"Showing (\d+) - (\d+) of (\d+) propert(?:y|ies)\b", source))
    if len(ranges) != 1:
        raise ValueError("No verifiable result range. The selection may have no listings.")
    first, last, total = map(int, ranges.pop())
    cards = re.findall(r"<article\b[^>]*>(.*?)</article>", source, re.S)
    if (first != (page - 1) * 15 + 1 or last != min(page * 15, total)
            or first > last or not cards or source.count("<article") != len(cards)):
        raise ValueError("Missing cards or inconsistent page range.")
    if last == total and any(int(n) > page for n in re.findall(r"[?&;]page=(\d+)", source)):
        raise ValueError("The page links to more results than its range shows.")
    expected = last - first + 1
    warnings = []
    if len(cards) != expected:
        warnings.append(f"Site range indicates {expected} listings but the page contains {len(cards)} cards.")
    rows, seen, skipped = [], set(), []
    for position, card in enumerate(cards, 1):
        try:
            row = parse_card(card)
            if row["url"] in seen:
                raise ValueError("Duplicate listing link.")
            seen.add(row["url"])
            rows.append(row)
        except ValueError as exc:
            skipped.append(f"Card {position}: {exc}")
    if not rows:
        raise ValueError("No verifiable rental listings.")
    if skipped:
        warnings.append(f"Skipped {len(skipped)} unreadable or duplicate cards.")
    return rows, total, last == total, warnings, skipped


def run(argv):
    url = BASE
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--region", choices=REGIONS,
                            type=lambda value: next((r for r in REGIONS if plain(r) == plain(value)), value))
        parser.add_argument("--page", type=int, default=1)
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        if args.page < 1:
            raise Invalid("Page must be positive.")
        if args.region:
            url += "/" + args.region
        if args.page > 1:
            url += f"?page={args.page}"
        source = nzfetch.fetch_text(url, allowed_hosts={"www.propertybrokers.co.nz"},
                                    timeout=15, max_bytes=2_000_000, same_page=True)
        rows, total, last, warnings, skipped = parse(source, args.region, args.page)
        meta = provenance(url, OWNER)
        meta.update(region=args.region, total=total, page=args.page, returned=len(rows),
                    partial=bool(warnings), warnings=warnings, skipped=skipped,
                    complete=not warnings and total == len(rows), paging_complete=last,
                    next_page=None if last else args.page + 1,
                    listing_date=None, note=NOTE + (" No matching regional listings. National fallback results excluded."
                                                   if total == 0 else ""), terms_url=SITE + "/termsofuse")
        return result_envelope(rows, meta)
    except nzfetch.UnexpectedReply as exc:
        if exc.status == 404 and args.page > 1:
            return error_envelope(2, "Page not found. Check the current listing range.", provenance(url, OWNER))
        return error_envelope(6, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return error_envelope(2 if isinstance(exc, Invalid) else 6, str(exc), provenance(url, OWNER))


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"Page {meta['page']} | {meta['returned']} of {meta['total']} matches")
        print(meta["note"])
        if meta["partial"]:
            print("Partial page.", *meta["warnings"], *meta["skipped"])
        for row in out["results"]:
            print(f"{row['display_address']} | NZD {row['weekly_rent_nzd']}/week")
            print(" | ".join(f"{key} {row[key] if row[key] is not None else 'unknown'}"
                             for key in ("bedrooms", "bathrooms", "garages")))
            print(row["url"])
        if meta["next_page"]:
            print("Continue with --page", meta["next_page"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
