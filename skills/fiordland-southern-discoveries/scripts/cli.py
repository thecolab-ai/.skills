#!/usr/bin/env python3
"""Read advertised Southern Discoveries prices and durations by destination."""
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, error_envelope, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.southerndiscoveries.co.nz"
URL = f"https://{HOST}/compare/"
OWNER = "Southern Discoveries"
TERMS = f"https://{HOST}/terms-of-use/"
NOTE = ("Starting prices including GST, subject to change. Price by departure point, date and age unknown. "
        "Departure groups are menu labels. Verify departure and duration details with the operator. "
        "Any times shown are New Zealand local time (Pacific/Auckland).")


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


def clean(value):
    if not isinstance(value, str):
        raise ValueError("Missing or unreadable text")
    value = html.unescape(value)
    if not value.strip() or "\ufffd" in value or "<" in value:
        raise ValueError("Missing or unreadable text")
    return " ".join(value.split())


def names(values):
    if not isinstance(values, list) or not values:
        raise ValueError("Expected comparison labels")
    return [clean(v["name"]) for v in values]


def title_key(value):
    words = re.sub(r"\band\b", "&", plain(value))
    return " ".join(words.replace("&", " & ").replace(",", " ").split())


def food_options(item):
    menu = item.get("experienceFoodMenu")
    if not isinstance(menu, list) or not menu:
        return None
    try:
        return [clean(entry["description"]) for entry in menu]
    except (ValueError, KeyError, TypeError):
        # Do not publish a partial menu that might omit a condition.
        return None


def experience(item):
    price = clean(item["price"])
    url = clean(item["pageUrl"])
    if not re.fullmatch(r"[1-9][0-9]*(?:\.[0-9]{2})?", price) or not url.startswith(f"https://{HOST}/"):
        raise ValueError("Bad price or product link")
    groups = names(item["departure"])
    departs = names(item["journeyDeparts"])
    if departs == ["-"]:
        departs = []
    warning = None
    if departs and set(groups) != set(departs):
        warning = "Departure menu and journey details differ. Confirm starting point."
    return dict(title=clean(item["title"]), destination=clean(item["location"]).replace("-", " ").title(),
                from_nzd=price, departure_groups=groups, journey_departs=departs or None,
                departure_warning=warning, total_duration_label=clean(item["duration"]),
                main_duration=clean(item["experienceDuration"]),
                outbound_transport=names(item["transport"]), outbound_duration=clean(item["transportDuration"]),
                return_transport=names(item["returnTransport"]), return_duration=clean(item["returnDuration"]),
                food_options=food_options(item), product_url=url)


def parse(page):
    if re.search(r'<(?:a|link)\b[^>]*(?:rel\s*=\s*["\x27]?next\b|[?&]page=\d+)|\bload-more\b', page, re.I):
        raise ValueError("Unexpected pagination")
    if 'from ${{this.compare1.price}}' not in page or page.count("const compareItems = ") != 1:
        raise ValueError("Missing comparison data or price basis")
    raw = page.split("const compareItems = ", 1)[1].lstrip()
    items, end = json.JSONDecoder().raw_decode(raw)
    if not isinstance(items, list) or not raw[end:].lstrip().startswith(";") or "</script>" not in raw[end:]:
        raise ValueError("Incomplete comparison data")
    rows, skipped = [], []
    for i, item in enumerate(items, 1):
        try:
            rows.append(experience(item))
        except (ValueError, KeyError, TypeError):
            label = item.get("title") if isinstance(item, dict) else None
            skipped.append(f'#{i} {label if isinstance(label, str) and label.strip() else "(untitled)"}')
    if not rows:
        raise ValueError("No verifiable experiences")
    meta = provenance(URL, OWNER)
    meta.update(total=len(items), partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                paging_complete=True, price_date=None, note=NOTE, terms_url=TERMS)
    return rows, meta


def fetch_text(url):
    data, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, max_bytes=2_000_000, timeout=20)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested page")
    return data.decode("utf-8-sig")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--destination", help="Exact comparison destination, such as Te Anau")
    parser.add_argument("--departure", help="exact departure menu group, not a confirmed starting point")
    parser.add_argument("--search", help="Text in the experience title")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        place = plain(args.destination)
        departure = plain(args.departure)
        literal = plain(args.search)
        term = title_key(args.search)
        if ((args.destination is not None and not place) or (args.departure is not None and not departure)
                or (args.search is not None and not term)):
            raise Invalid("Supply nonblank filters")
        page = fetch_text(URL)
        rows, meta = parse(page)
        # A substring may start inside a word, e.g. "and Jet" in "Fiordland Jet".
        matches = [r for r in rows if (literal in plain(r["title"]) or term in title_key(r["title"]))
                   and (not departure or departure in map(plain, r["departure_groups"]))
                   and (not place or place == plain(r["destination"]))]
        if not matches:
            if meta["partial"]:
                return error_envelope(6, "No verified match in partial comparison", meta)
            options = ", ".join(sorted({r["destination"] for r in rows}))
            return error_envelope(2, "No matching experience. Destinations include " + options, meta)
        meta["returned"] = len(matches)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify comparison. {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, URL)
        print("{returned} of {total} entries | single page | price date unknown | retrieved {retrieved_at}".format(**meta))
        print(meta["note"], TERMS)
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            print("{title} | {destination} | from NZD {from_nzd} | {product_url}".format(**row))
            print("  Menu groups", ", ".join(row["departure_groups"]), "| journey departs",
                  ", ".join(row["journey_departs"] or ["not supplied"]))
            if row["food_options"]:
                print("  Food and drink options (check inclusions)", " | ".join(row["food_options"]))
            if row["departure_warning"]:
                print(" ", row["departure_warning"])
            print("  Total as labelled", row["total_duration_label"], "| main experience", row["main_duration"])
            for part in ("outbound", "return"):
                print(" ", part, ", ".join(row[part + "_transport"]), row[part + "_duration"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
