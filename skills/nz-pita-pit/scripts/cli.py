#!/usr/bin/env python3
"""Look up New Zealand Pita Pit branches in the public directory."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://www.pitapit.co.nz/store-locator"
OWNER = "Pita Pit New Zealand"
WARNING = ("Undated listings. Hours may temporarily change. Confirm with the branch. "
           "Keep ambiguous times as printed. Holiday hours and current opening are unknown.")
CARD = '<div class="loc_item">'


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def branch(card):
    head, sep, body = card.partition('<div class="collapse-able collapse">')
    name, = re.findall(r"<h6>(.*?)</h6>", head, re.S)
    address, = re.findall(r'<div class="text_part">(.*?)</div>', head, re.S)
    details, end, _ = body.partition("</div>")
    if not sep or not end or not details.strip().startswith("<h6>CONTACT</h6>"):
        raise ValueError("Incomplete contact panel")
    phones = re.findall(r'<a href="tel:([^"]+)">([^<]+)</a>', details)
    phone = None
    if phones:
        (number, label), = phones
        phone = label.strip()
        if phone != number.strip() or not re.fullmatch(r"[0-9() -]{8,18}", phone):
            raise ValueError("Inconsistent branch phone")
    elif 'tel:' in details or ">P:" in details:
        raise ValueError("Changed phone markup")

    # Three published headings precede the schedule. Some branches have only contacts.
    content = clean(details)
    hours = None
    parts = re.split(r"\(OPERATING HOURS BELOW MAY DIFFER\)|OPENING HOURS|Store hours:", content)
    if len(parts) > 1:
        _, schedule = parts
        hours = schedule.strip()
        if ("@" in hours or not hours.startswith("Mon") or "Sun" not in hours
                or not re.search(r"\d|closed", hours, re.I)):
            raise ValueError("Incomplete or changed weekly hours")
    elif not re.fullmatch(r"CONTACT P: [0-9() -]+ E: \S+@\S+", content):
        raise ValueError("Unrecognised schedule")
    return dict(name=clean(name), address=clean(address), phone=phone, hours_text=hours)


def address_key(text):
    aliases = {"rd": "road", "st": "street", "dr": "drive", "ave": "avenue",
               "ln": "lane", "mt": "mount"}
    return " ".join(aliases.get(word, word) for word in re.split(r"[,.\s]+", plain(text)) if word)


def pin(marker):
    try:
        lat, lon = float(str(marker["lat"])), float(str(marker["lng"]))
    except (KeyError, ValueError):
        return None
    if -90 <= lat <= 90 and -180 <= lon <= 180 and (lat or lon):
        return [lon, lat]
    return None


def parse(page, skipped=None):
    page = re.sub(r"<!--.*?-->|<(script|style)\b[^>]*>.*?</\1>", "", page, flags=re.S | re.I)
    if ("</html>" not in page or "\ufffd" in page
            or re.search(r"""\brel\s*=\s*['"]?next\b|>Load more<|>Next page<""", page, re.I)):
        raise ValueError("Incomplete or paged directory")
    map_json, = re.findall(r'<div id="map"\s+data-info="([^"]+)"', page)
    locations = json.loads(html.unescape(map_json))
    if not isinstance(locations, list) or not locations:
        raise ValueError("Missing map inventory")
    cards = page.split(CARD)[1:]
    count = len(locations)
    if len(cards) != 2 * count:
        raise ValueError("Expected map and list cards for every branch")
    # Missing fields can be attributed to one card. Unpaired addresses cannot.
    address_field = 'class="text_part"'
    if page.count(address_field) != sum(
            card.partition('<div class="collapse-able collapse">')[0].count(address_field) for card in cards):
        raise ValueError("Address outside a recognised branch heading")
    names = [m.get("title") if isinstance(m, dict) else None for m in locations]
    counts = Counter(n for n in names if isinstance(n, str))
    stores = []
    for i, (name, marker) in enumerate(zip(names, locations)):
        try:
            store = branch(cards[i])
            if store != branch(cards[count + i]):
                raise ValueError("Map and list disagree")
            if not store["name"] or name != store["name"] or marker.get("address") != store["address"]:
                raise ValueError("Branch and map disagree")
            if counts[name] != 1:
                raise ValueError("Duplicate branch name")
        except ValueError as exc:
            if skipped is None:
                raise
            heading = re.search(r"<h6>(.*?)</h6>", cards[i].split('<div class="collapse-able')[0], re.S)
            label = name if isinstance(name, str) and name else (clean(heading[1]) if heading else "")
            label = label or f"branch {i + 1}"
            skipped.append(dict(name=label, reason=str(exc)))
            continue
        store["address"] = store["address"] or None
        store["coordinates"] = pin(marker)
        stores.append(store)
    return stores


def fetch(skipped=None):
    raw, _, final = nzfetch.fetch_bytes(SOURCE, timeout=15, max_bytes=2_000_000, allowed_hosts={"www.pitapit.co.nz"})
    if final.partition("#")[0].removesuffix("/") != SOURCE:
        raise ValueError("Unexpected source redirect")
    return parse(raw.decode("utf-8"), skipped)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("place", nargs="?", help="branch name, address or postcode substring")
    add_spatial_arguments(parser)
    parser.add_argument("--json", action="store_true")
    skipped = []

    def meta():
        return dict(provenance(SOURCE, OWNER), partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)

    try:
        args = parser.parse_args(argv)
        term = plain(args.place)
        key = address_key(args.place)
        if (args.place is not None or not args.bbox) and not any(c.isalnum() for c in term):
            raise InputError("Supply a store name or place")
        stores = fetch(skipped)
        count = len(stores) + len(skipped)
        rows = []
        for store in stores:
            if not any(term in plain(value) or key in address_key(value)
                       for value in (store["name"], store["address"])):
                continue
            if args.bbox:
                if not store["coordinates"]:
                    skipped.append(dict(name=store["name"], reason="Missing or invalid map pin"))
                    continue
                lon, lat = store["coordinates"]
                west, south, east, north = args.bbox
                if not (west <= lon <= east and south <= lat <= north):
                    continue
            rows.append(store)
        if not rows:
            if skipped:
                raise ValueError("Cannot verify matches in an incomplete directory")
            raise InputError("No matching Pita Pit listing")
        info = dict(meta(), total=len(rows), directory_count=count, paging_complete=True,
                    time_zone="Pacific/Auckland", latest_data=None, warning=WARNING)
        if args.format == "geojson":
            features = [dict(type="Feature", properties=s,
                             geometry=dict(type="Point", coordinates=s["coordinates"]) if s["coordinates"] else None)
                        for s in rows]
            result = geojson_envelope(features, info)
        else:
            result = result_envelope(rows, info)
    except InputError as exc:
        result = error_envelope(2, str(exc), meta())
    except nzfetch.Blocked as exc:
        result = error_envelope(4, f"Blocked: {exc}", meta(), retry_after=getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        result = error_envelope(5, f"Network error: {exc}", meta())
    except ValueError as exc:
        result = error_envelope(6, f"Could not verify branch directory: {exc}", meta())
    machine = "--json" in argv or "--format" in argv or any(arg.startswith("--format=") for arg in argv)
    if machine:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], SOURCE, file=sys.stderr)
    else:
        print(f"{len(rows)} of {count} listed branches (Pacific/Auckland)")
        for row in rows:
            print(row["name"], row["address"] or "address unknown", row["phone"] or "phone unknown", sep=" — ")
            print(row["hours_text"] or "hours unknown")
            if row["coordinates"]:
                print("Map pin (longitude, latitude)", *row["coordinates"])
        print(result["meta"]["warning"])
        print(SOURCE, "retrieved", result["meta"]["retrieved_at"])
    if skipped and not machine:
        print("Skipped", len(skipped), ", ".join(item["name"] for item in skipped), file=sys.stderr)
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
