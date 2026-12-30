#!/usr/bin/env python3
"""Read one public Barfoot and Thompson residential sale page by suburb."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Barfoot & Thompson"
SITE = "https://www.barfoot.co.nz"
BASE = SITE + "/properties/residential/for-sale"
LICENCE = "Personal non-commercial use only, all rights reserved"
NOTE = ("One results page. Total includes excluded cards. First Look and restricted cards omitted. "
        "Listing date, availability and omitted values unknown. Sale terms are as advertised, in NZD. "
        "Do not infer missing years or future deadlines.")


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested resource")
    return body.decode("utf-8")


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


def suburb_slug(value):
    return plain(value).replace(" ", "-")


def path(suburb, number):
    root = "/properties/residential/for-sale/suburb=" + suburb
    return root if number == 1 else root + "/page=" + str(number)


def attribute(page, name):
    values = re.findall(r'\s' + re.escape(name) + r'="([^"]*)"', page)
    if len(values) != 1:
        raise ValueError(f"Missing or repeated {name} field.")
    return html.unescape(values[0])


def public(card):
    fields = ("IsFirstLookListing", "IsPartiallyHidden", "IsFirstLookLocked", "DisableListingNavigation",
              "DisableCarousel")
    if any(type(card[k]) is not bool for k in fields):
        raise ValueError("Unrecognised access flags.")
    return not any(card[k] for k in fields) and all(
        card[k] in (None, "") for k in ("FirstLookLabel", "FirstLookOverlayText", "FirstLookOverlayButtonText",
                                        "FirstLookOverlayAction"))


def count(value):
    if type(value) is not int or value < 0:
        raise ValueError("Unexpected room count.")
    return value or None


def text(value, required=True):
    if not required and value in (None, ""):
        return None
    if not isinstance(value, str) or not value.strip() or "<" in value or ">" in value:
        raise ValueError("Missing or unexpected listing text.")
    return value.strip()


def listing(card, suburb):
    if plain(text(card["Suburb"])) != plain(suburb):
        raise Invalid("The site returned other suburbs. Check the suburb spelling and page.")
    ref = card["SourceRefNo"]
    link = text(card["RelativeUrl"])
    if (type(ref) is not int or ref <= 0 or card["Sold"] is not False or card["IsLease"] is not False
            or card["LineOfBusiness"] != 4 or not re.fullmatch(
                rf"property/residential/[a-z0-9-]+/{suburb}/(?:[a-z0-9-]+/)?{ref}", link)):
        raise ValueError("Unverified residential sale link or status.")
    open_home = text(card.get("NextOpenHome"), False)
    if open_home:
        datetime.fromisoformat(open_home.replace("Z", "+00:00"))
        if "T" not in open_home:
            raise ValueError("Missing open home time.")
    return dict(reference=ref, street=text(card["Street"]), suburb=card["Suburb"],
                sale_terms=text(card["Price"]), bedrooms=count(card["Bed"]), bathrooms=count(card["Bath"]),
                car_spaces=count(card["Car"]) if card.get("Car") is not None else None, next_open_home=open_home,
                floor_area=text(card["FormattedFloorArea"], False), land_area=text(card["FormattedLandArea"], False),
                url=SITE + "/" + link)


def parse(page, suburb, number, meta):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    if page.count("</html>") != 1 or "\ufffd" in page:
        raise ValueError("Incomplete HTML.")
    component, = re.findall(r"<bntt-listing-search-results\b([^>]*)>\s*</bntt-listing-search-results>", page)
    for flag in ("[is-not-found]", "[is-user-authenticated]"):
        if flag in component and attribute(component, flag) != "false":
            raise ValueError("Unexpected search or access state.")
    if plain(attribute(component, "heading")) != plain("properties-for-sale-in-" + suburb):
        raise ValueError("Different search heading.")
    summary = re.sub("<[^>]+>", "", attribute(component, "summary"))
    filters = ["Residential", suburb, "Any price", "All types", "Any bed", "Any bath", "Any land"]
    if [plain(part) for part in summary.split("|")] != [plain(part) for part in filters]:
        raise ValueError("Unexpected search filters.")
    cards = json.loads(attribute(component, "listings-json"))
    info = json.loads(attribute(component, "listings-page-json"))
    if not isinstance(info, dict) or not isinstance(cards, list):
        raise ValueError("Unexpected listings format.")
    if not all(type(info[k]) is int and info[k] >= 0 for k in ("CurrentPage", "PageSize", "ItemCount")):
        raise ValueError("No verifiable page counts.")
    total, size = info["ItemCount"], info["PageSize"]
    if info["IsFirstLookFiltered"] is not False:
        raise ValueError("Search results were filtered.")
    if not total:
        # The site resets both page fields to zero and omits the range on an empty first page.
        if (number != 1 or cards or size or info["CurrentPage"] or info["Showing"] is not None
                or info["ShowingBottom"] is not None or info["PreviousPageUrl"] != "" or info["NextPageUrl"] != ""
                or type(info["FirstLookListingResultCount"]) is not int or info["FirstLookListingResultCount"]
                or '[is-not-found]="false"' not in component
                or re.search(r"""rel\s*=\s*['"]?next\b|maintenance|unavailable|unable to load""", page, re.I)):
            raise ValueError("Unverified empty search.")
        next_path = ""
    else:
        if not size or not info["CurrentPage"]:
            raise ValueError("Missing page size or page number.")
        first = (number - 1) * size + 1
        last = min(number * size, total)
        if first > total or info["CurrentPage"] != number:
            raise Invalid("Page outside the advertised range or not returned.")
        label = f"{first} - {last} of {total} " + ("property" if total == 1 else "properties")
        next_path = path(suburb, number + 1) if last < total else ""
        if (len(cards) != last - first + 1 or info["NextPageUrl"] != next_path
                or info["PreviousPageUrl"] != (path(suburb, number - 1) if number > 1 else "")):
            raise ValueError("Incomplete results or inconsistent page controls.")
        if info["Showing"] != "Showing " + label or info["ShowingBottom"] != label:
            raise ValueError("Inconsistent displayed range.")
    rows, skipped = [], []
    candidates = []
    for pos, card in enumerate(cards, 1):
        try:
            if public(card):
                candidates.append((pos, card))
        except (KeyError, ValueError, TypeError):
            skipped.append(dict(position=pos, name=f"Card {pos}", reason="Unverified public access."))
    references = Counter(c["SourceRefNo"] for _, c in candidates if type(c.get("SourceRefNo")) is int)
    mismatches = 0
    for pos, card in candidates:
        name = f"Card {pos}"
        try:
            ref = card["SourceRefNo"]
            if type(ref) is int and ref > 0:
                name = f"Listing {ref}"
                if references[ref] > 1:
                    raise ValueError("Duplicate reference.")
            rows.append(listing(card, suburb))
        except (KeyError, ValueError, TypeError) as exc:
            mismatches += isinstance(exc, Invalid)
            skipped.append(dict(position=pos, name=name, reason=str(exc)))
    if mismatches > 1 or (mismatches and not rows):
        raise Invalid("The site returned other suburbs. Check the suburb spelling and page.")
    skipped.sort(key=lambda entry: entry["position"])
    meta.update(skipped_count=len(skipped), skipped=skipped, partial=bool(skipped))
    if total and not rows:
        raise ValueError("No verifiable public listings.")
    meta.update(page=number, page_size=size, reported_total=total, displayed_on_page=len(cards),
                excluded_on_page=len(cards) - len(rows), returned=len(rows), paging_complete=not next_path,
                next_page=number + 1 if next_path else None, complete=len(rows) == total,
                currency="NZD", listing_date=None, note=NOTE)
    if not total:
        meta["note"] = "No sale listings displayed. Availability unknown. " + NOTE
    return result_envelope(rows, meta)


def run(argv):
    meta = provenance(BASE, OWNER, licence=LICENCE)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("suburb")
        parser.add_argument("--page", type=int, default=1)
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        suburb = suburb_slug(args.suburb)
        if not re.fullmatch(r"[a-z]+(?:-[a-z]+)*", suburb) or len(suburb) > 80 or not 1 <= args.page <= 999:
            raise Invalid("Use a suburb with letters, spaces or hyphens and a positive page number up to 999.")
        url = SITE + path(suburb, args.page)
        meta["source_url"] = url
        page = fetch_text(url, allowed_hosts={"www.barfoot.co.nz"}, timeout=12, max_bytes=2_000_000)
        meta = provenance(url, OWNER, licence=LICENCE)
        return parse(page, suburb, args.page, meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=getattr(exc, "retry_after", None))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except (ValueError, KeyError) as exc:
        return error_envelope(6, f"Could not verify sale listings: {exc}", meta)


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']} | {LICENCE}")
        print("Page {page} | {returned} public | {excluded_on_page} excluded | "
              "{reported_total} reported in search | next {next_page}".format(**meta))
        print(meta["note"])
        for skip in meta["skipped"]:
            print("Skipped", skip["name"], skip["reason"])
        for row in out["results"]:
            print("{reference} | {street}, {suburb} | {sale_terms}".format(**row))
            for key in ("bedrooms", "bathrooms", "car_spaces", "floor_area", "land_area", "next_open_home"):
                if row[key] is not None:
                    print(" ", key.replace("_", " "), row[key])
            print(row["url"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
