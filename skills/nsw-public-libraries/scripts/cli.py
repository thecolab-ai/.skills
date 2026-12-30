#!/usr/bin/env python3
"""Search the State Library of NSW via NSW.net map by branch label, address or map area."""
import argparse
from collections import Counter
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.nswnet.net"
URL = f"https://{HOST}/libraries-list"
OWNER = "State Library of NSW via NSW.net"
NOTICE = ("Directory map only. Page date only (time zone unspecified). Approximate pins. "
          "Location currency, service links, hours and access unverified.")
MIN_LOCATIONS = 330


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def read_page(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if final.partition("#")[0].rstrip("/") != url.rstrip("/"):
        raise ValueError("Unexpected source redirect")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--search", help="substring of library name, service, address or postcode")
    p.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    p.add_argument("--format", choices=("json", "geojson"))
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if args.search is not None:
        args.search = plain(args.search.replace(",", " "))
        if not args.search or (args.search.isdigit() and not re.fullmatch("[0-9]{4}", args.search)):
            p.error("expected a library name, service, address or postcode")
    if not args.search and not args.bbox:
        p.error("provide --search or --bbox")
    return args


def clean(value):
    text = " ".join(html.unescape(value).split())
    if not text:
        raise ValueError("empty directory field")
    return text


def location(feature):
    geo = feature["geometry"]
    if feature["type"] != "Feature" or geo["type"] != "Point":
        raise ValueError("changed map geometry")
    lon, lat = geo["coordinates"]
    if not 140 <= lon <= 155 or not -38 <= lat <= -27:
        raise ValueError("unexpected library pin")
    info = feature["properties"]
    description = info["description"]
    if "\ufffd" in description:
        raise ValueError("unreadable directory entry")
    name, = re.findall(r"<h2>([^<]+)</h2>", description)
    service, = re.findall(r'<a href="(/libraries-list/[-a-z0-9_]+)"[^>]*>([^<]+)</a>', description)
    fields = re.findall(r'<span class="([^"]+)">([^<]+)</span>', description)
    address = {key: clean(value) for key, value in fields}
    required = {"address-line1", "locality", "administrative-area", "postal-code", "country"}
    if (len(fields) != len(address) or set(address) - {"address-line2"} != required
            or address["country"] != "Australia" or not re.fullmatch("[0-9]{4}", address["postal-code"])
            or "Related Library" not in description or not re.fullmatch("[0-9]+", info["entity_id"])):
        raise ValueError("changed map address or service fields")
    lines = [address[key] for key in ("address-line1", "address-line2") if key in address]
    return dict(name=clean(name), address=", ".join(lines), locality=address["locality"],
                state=address["administrative-area"], postcode=address["postal-code"],
                service=clean(service[1]), service_url=f"https://{HOST}" + service[0],
                longitude=lon, latitude=lat, directory_id=info["entity_id"])


def directory(raw, today):
    raw = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
    marker = '"features":'
    if "</html>" not in raw or raw.count(marker) != 1:
        raise ValueError("incomplete or changed map")
    modified, = re.findall(r'property="article:modified_time" content="([^"]+)"', raw)
    stamp = datetime.strptime(modified, "%a, %m/%d/%Y - %H:%M")
    if (today - stamp.date()).days < -1:
        raise ValueError("directory page dated in the future")
    before, after = raw.split(marker)
    features, end = json.JSONDecoder().raw_decode(after)
    if "\ufffd" in before or "\ufffd" in after[end:]:
        raise ValueError("unreadable directory page")
    if not isinstance(features, list) or len(features) < MIN_LOCATIONS:
        raise ValueError("unexpectedly short directory")
    parsed, skipped = [], []
    counts = Counter()
    for pos, item in enumerate(features, 1):
        # A readable ID still conflicts with other pins if its geometry is bad.
        info = item.get("properties") if isinstance(item, dict) else None
        directory_id = info.get("entity_id") if isinstance(info, dict) else None
        if isinstance(directory_id, str):
            counts[directory_id] += 1
        try:
            parsed.append((pos, location(item)))
        except (ValueError, KeyError, TypeError, OverflowError):
            description = info.get("description") if isinstance(info, dict) else None
            name = re.search(r"<h2>([^<]+)</h2>", description) if isinstance(description, str) else None
            label = html.unescape(name.group(1)).strip() if name else None
            skipped.append(dict(position=pos, name=label or f"Map pin {pos}", reason="Invalid map entry"))
    rows = []
    for pos, row in parsed:
        if counts[row["directory_id"]] > 1:
            skipped.append(dict(position=pos, name=row["name"], reason="Duplicate directory ID"))
        else:
            rows.append(row)
    return rows, stamp.isoformat(timespec="minutes"), skipped


def matches_text(row, term):
    if term.isdigit():
        return term == row["postcode"]
    address = plain(row["address"].replace(",", " ") + " " + row["locality"])
    fields = (address, plain(row["name"].replace(",", " ")), plain(row["service"].replace(",", " ")))
    # A literal substring may end with a four-digit street number.
    if any(term in field for field in fields):
        return True
    # Accept a pasted street and town, with optional state and exact postcode.
    phrase, _, postcode = term.rpartition(" ")
    if re.fullmatch("[0-9]{4}", postcode):
        if postcode != row["postcode"]:
            return False
        if any(phrase in field for field in fields):
            return True
        term = phrase
    return " " in term and (address + " " + plain(row["state"])).endswith(term)


def select(rows, args):
    matches = []
    for row in rows:
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= row["longitude"] <= east and south <= row["latitude"] <= north):
                continue
        if args.search and not matches_text(row, args.search):
            continue
        matches.append(row)
    return sorted(matches, key=lambda x: x["name"].casefold())


def display(rows, meta):
    print(f"{OWNER} | {URL}\nPage modified {meta['latest_data']} | retrieved {meta['retrieved_at']}")
    print(f"{len(rows)} matches from {meta['directory_count']} listed locations | {meta['warning']}")
    if meta["partial"]:
        print("Skipped", meta["skipped_count"], meta["skipped"])
    for r in rows:
        print(f"{r['name']} | {r['address']} | {r['locality']} {r['state']} {r['postcode']}\n"
              f"  {r['service']} | {r['service_url']}")


def feature(row):
    return {"type": "Feature", "properties": row,
            "geometry": {"type": "Point", "coordinates": [row["longitude"], row["latitude"]]}}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or any(arg.split("=")[0] == "--format" for arg in argv)
    url = URL
    meta = provenance(url, OWNER)
    try:
        args = arguments(argv)
        raw = read_page(url, allowed_hosts=[HOST], timeout=20, max_bytes=2_000_000)
        today = datetime.now(timezone.utc).date()
        listed, modified, skipped = directory(raw, today)
        warning = NOTICE
        if (today - datetime.fromisoformat(modified).date()).days > 730:
            warning = "Directory over two years old. " + warning
        rows = select(listed, args)
        meta = provenance(url, OWNER, licence="State Library of NSW copyright terms", latest_data=modified)
        meta.update(directory_count=len(listed)+len(skipped), total_count=len(rows), returned=len(rows),
                    skipped_count=len(skipped), skipped=skipped, partial=bool(skipped),
                    paging_finished=True, warning=warning)
        if not rows:
            if skipped:
                raise ValueError("Skipped locations may match the filters")
            raise InvalidInput("no listed location matched, check name, address or map area")
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid directory data: "}
        message = prefix.get(code, "") + str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, meta,
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
            if meta.get("skipped"):
                print("Skipped", meta["skipped_count"], meta["skipped"], file=sys.stderr)
        return code

    if args.format == "geojson":
        print(json.dumps(geojson_envelope([feature(r) for r in rows], meta)))
    elif machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
