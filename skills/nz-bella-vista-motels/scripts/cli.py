#!/usr/bin/env python3
"""List Bella Vista motels or read office hours, features and room headings for one town."""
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

OWNER = "Bella Vista"
BASE = "https://www.bellavista.co.nz"
INDEX = BASE + "/our-motels"
NOTE = "Update date unknown. Published listings only. Prices and vacancies unknown."
ROOMS = ("Local time Pacific/Auckland. Booking confirmation determines access times. "
         "Guest and bed labels are raw headings and may conflict with room descriptions. "
         "Actual capacity and bed configuration unknown.")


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


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.bellavista.co.nz"}, timeout=15, max_bytes=500_000)
    page = body.decode("utf-8")
    if (final.split("#", 1)[0].removesuffix("/") != url or "</html>" not in page
            or re.search(r"""rel\s*=\s*['"]?next\b|>Load more<""", page, re.I)):
        raise ValueError("Unexpected redirect, incomplete or paginated page")
    return re.sub(r"<(script|style|svg|noscript)\b.*?</\1>|<!--.*?-->", "", page, flags=re.S | re.I)


def clean(value):
    out = " ".join(html.unescape(re.sub("<[^>]+>", " ", value)).split())
    if not out or "\ufffd" in out:
        raise ValueError("Missing or unreadable field")
    return out


def key(name):
    parts = unicodedata.normalize("NFD", name.strip().casefold())
    return "-".join("".join(c for c in parts if not unicodedata.combining(c)).split())


def directory(page):
    count, = re.findall(r"Accommodation Nationwide operates (\d+) motels across New Zealand", clean(page))
    entries = re.findall(r'<a href="/our-motels/([^"]*)" data-category="Navigation" '
                         r'data-action="Header Link" data-name="([^"]*)">(.*?)</a>', page, re.S)
    rows, skipped = [], []
    for i, (slug, label, name) in enumerate(entries, 1):
        try:
            town = clean(name)
            if not re.fullmatch("[a-z-]+", slug) or clean(label) != town or key(town) != slug:
                raise ValueError("Destination and link disagree")
            rows.append(dict(destination=town, slug=slug, url=INDEX + "/" + slug))
        except ValueError:
            skipped.append(f"destination {i} " + (label or "unknown"))
    if not rows or len(entries) != int(count) or len({r["slug"] for r in rows}) != len(rows):
        raise ValueError("Incomplete or duplicate Bella Vista directory")
    return rows, skipped


def features(page):
    """Only quote the property's features list. Missing or changed lists are unknown."""
    blocks = re.findall(r'<div class="features__list motel_features__list_readmore [^"]*">(.*?)</div>',
                        page, re.S)
    if len(blocks) != 1:
        return None
    items = re.findall(r"<li\b[^>]*>(.*?)</li>", blocks[0], re.S)
    if not items or len(items) != blocks[0].count("<li"):
        return None
    try:
        return [clean(item) for item in items]
    except ValueError:
        return None


def room_labels(entry):
    labels = re.findall(r"<span>\s*([^<]*?(?:<sup>2</sup>)?)</span>", entry, re.S)
    # Exclude the title and label wrappers. A malformed span is not an omitted bed label.
    if len(labels) not in (2, 3) or entry.count("<span") != len(labels) + 2:
        raise ValueError("Unexpected room labels")
    guests = clean(labels[0])
    beds = clean(labels[1]) if len(labels) == 3 else None
    area = clean(labels[-1].replace("<sup>2</sup>", "²"))
    if not re.fullmatch(r"\d+ people", guests) or not area.endswith("m²"):
        raise ValueError("Unrecognised guest count or floor area")
    return dict(guest_label=guests, bed_label=beds, floor_area=area)


def rooms(page, destination):
    # Property headings vary in spelling and branding, even within the directory.
    canonical = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    if [u.removesuffix("/") for u in canonical] != [INDEX + "/" + key(destination)]:
        raise ValueError("Wrong motel")
    address, = re.findall(r'class="motel_location [^"]*">\s*<span[^>]*>(.*?)</span>', page, re.S)
    times = re.findall(r'<div class="motel_\w+ motel__checkin_checkout[^"]*">\s*'
                       r'<span>([^<]*)</span>\s*<span>([^<]*)</span>', page)
    if [clean(k) for k, _ in times] != ["Check-in", "Check-out", "Office Hours Weekdays", "Weekends"]:
        raise ValueError("Missing office or check-in labels")
    hours = {clean(k): clean(v) for k, v in times}
    if not all(re.search(r"\d", v) or v.lower() == "closed" for v in hours.values()):
        raise ValueError("Unrecognised office hours")
    content, = re.findall(r'id="motel_rooms">(.*?)</section>', page, re.S)
    if not content.strip():
        return [], dict(destination=destination, address=clean(address), hours=hours,
                        room_warning="Room options could not be verified. " + ROOMS, partial=True, skipped=[])
    prefix, *panels = re.split(r'<div\b[^>]*\sclass="motal-room__list ', content)
    if (not panels or len(panels) != content.count("motal-room__list ")
            or any(marker in prefix for marker in ("motal-room__heading", "motal-room__details", 'id="room_'))):
        raise ValueError("Missing or incomplete room options")
    rows, skipped = [], []
    for i, panel in enumerate(panels):
        name = f"room_{i}"
        try:
            (heading, entry), = re.findall(r'<div class="motal-room__heading ([^>]+)>(.*?)</a>', panel, re.S)
            title, = re.findall(r"<h6\b[^>]*>(.*?)</h6>", entry, re.S)
            name = clean(title)
            if (not re.search(rf'\sid="heading{i}"', heading) or f'href="#room_{i}"' not in entry
                    or f'id="room_{i}"' not in panel or panel.count('id="room_') != 1
                    or panel.count("motal-room__details") != 1):
                raise ValueError("Inconsistent room link")
            rows.append(dict(room=name, **room_labels(entry)))
        except ValueError:
            skipped.append(name)
    if not rows:
        raise ValueError("No readable room options")
    warning = ROOMS
    if skipped:
        warning += f" Partial listing. Skipped {len(skipped)} unreadable options: " + ", ".join(skipped)
    if destination == "Fox Glacier":
        warning += " Fox Glacier's One Bedroom Family Unit has shown 20 people and conflicting bed types. Unverified."
    if destination == "Hamilton":
        warning += " Hamilton's One Bedroom Spa Unit bed label has conflicted with the detailed description."
    return rows, dict(destination=destination, address=clean(address), hours=hours, room_warning=warning,
                      partial=bool(skipped), skipped=skipped)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["list", "get"])
    parser.add_argument("town", nargs="?")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        if args.command == "get" and not plain(args.town) or args.command == "list" and args.town is not None:
            raise Invalid("Use list or get TOWN")
        rows, skipped = directory(fetch(INDEX))
        fields = dict(partial=bool(skipped), skipped=skipped)
        if args.command == "get":
            motel = next((r for r in rows if plain(r["destination"]) == plain(args.town)), None)
            if not motel:
                if skipped:
                    raise ValueError("Cannot verify destination. Skipped " + ", ".join(skipped))
                raise Invalid("Unknown Bella Vista town. Use list for published names.")
            url = motel["url"]
            page = fetch(url)
            rows, fields = rooms(page, motel["destination"])
            fields.update(features=features(page), directory_skipped=skipped, directory_skipped_count=len(skipped))
    except Invalid as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except ValueError as exc:
        code, message, retry = 6, f"Cannot verify Bella Vista listing: {exc}", None
    else:
        meta = provenance(url, OWNER, licence="Copyright " + OWNER)
        meta.update(**fields, directory_url=INDEX, updated_at=None, notice=NOTE,
                    total=len(rows) + len(fields["skipped"]), skipped_count=len(fields["skipped"]),
                    returned=len(rows), paging_complete=True)
        if not rows:
            meta.update(total=None, paging_complete=False)
            if args.json:
                print(json.dumps(error_envelope(6, fields["room_warning"], meta), ensure_ascii=False))
            else:
                print(fields["destination"], fields["address"], fields["room_warning"], sep="\n", file=sys.stderr)
                for k, v in fields["hours"].items():
                    print(k, v, file=sys.stderr)
                print(url, "retrieved", meta["retrieved_at"], file=sys.stderr)
            return 6
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(OWNER, len(rows), "entries |", meta["notice"])
            if skipped:
                print("Skipped", len(skipped), *skipped)
            if args.command == "get":
                print(fields["destination"], fields["address"], fields["room_warning"], sep="\n")
                for k, v in fields["hours"].items():
                    print(k, v)
                print("Advertised features", " | ".join(fields["features"] or ["unknown"]))
                for row in rows:
                    print(row["room"], row["guest_label"], row["bed_label"] or "Bed label not listed",
                          row["floor_area"], sep=" | ")
            else:
                for row in rows:
                    print(row["destination"], row["url"])
            print(url, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(f"{url} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
