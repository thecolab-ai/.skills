#!/usr/bin/env python3
"""Find New Zealand Locky Dock bike parking locations."""
import html
import argparse
import csv
import io
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, unquote, urlsplit
import time
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

SOURCE = "https://www.lockydock.co.nz/locations"
OWNER = "Big Street Bikers (Locky Dock)"
SHEET = "1R9hJZnPVj-sexnTZB_TLq9GUE7b82T9Xxvr1LswE8YU"
TAB = "796532406"
CSV = f"https://docs.google.com/spreadsheets/d/{SHEET}/gviz/tq?tqx=out:csv&gid={TAB}"
COUNT = CSV + "&tq=select%20count(A)"
SITE = "LD Site Name (short text)"
ADDRESS = "Street Address (short text)"
HEADER = ["Auckland " + SITE, "Latitude", "Longitude", ADDRESS]
SUBHEADER = [SITE, "", "", ADDRESS]


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def endpoint(url):
    parts = urlsplit(url)
    path = tuple(unquote(segment) for segment in parts.path.removesuffix("/").split("/"))
    return parts.scheme, parts.hostname, parts.port or 443, path, sorted(parse_qsl(parts.query, keep_blank_values=True))


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if endpoint(final) != endpoint(url):
        raise ValueError("Redirect changed the requested URL")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def require(valid):
    if not valid:
        raise ValueError("Directory changed or incomplete. Location coverage unknown.")


def fetch():
    page = fetch_text(SOURCE, allowed_hosts={"www.lockydock.co.nz"}, timeout=15, max_bytes=500000)
    require("</html>" in page and "fetch(CSV_URL)" in page and "/gviz/tq?tqx=out:csv&gid=" in page)
    for name, value in (("SHEET_ID", SHEET), ("SHEET_GID", TAB)):
        require(re.findall(rf'const {name}\s*=\s*"([^"]+)"', page) == [value])
    opts = dict(allowed_hosts={"docs.google.com"}, timeout=15, max_bytes=1000000)
    data = fetch_text(CSV, **opts)
    time.sleep(1.05)  # docs.google.com crawl delay
    count = fetch_text(COUNT, **opts)
    if read_csv(count) == [["count " + HEADER[0]]]:
        # A header-only count is also consistent with truncation. Verify the
        # complete structured query result before accepting zero sites.
        time.sleep(1.05)
        confirmation = fetch_text(COUNT.replace("out:csv", "out:json"), **opts)
        return data, count, confirmation
    return data, count


def coordinate(text, low, high):
    try:
        value = float(text)
    except ValueError:
        return None
    return value if low <= value <= high else None


def read_csv(raw):
    return [[field.strip() for field in row] for row in csv.reader(io.StringIO(raw.lstrip("\ufeff")), strict=True)
            if any(field.strip() for field in row)]


def parse(data, count, confirmation=None):
    header, *rows = read_csv(data)
    count_header, *totals = read_csv(count)
    require(header == HEADER and count_header == ["count " + HEADER[0]])
    if not rows:
        if totals == [["0"]]:
            return [], [], []
        require(not totals and confirmation)
        match = re.fullmatch(r"/\*O_o\*/\s*google\.visualization\.Query\.setResponse\((.*)\);",
                             confirmation.strip(), re.S)
        require(match)
        reply = json.loads(match[1])
        require(isinstance(reply, dict) and reply.get("status") == "ok" and "errors" not in reply)
        table = reply.get("table")
        require(isinstance(table, dict) and table.get("rows") == [] and
                table.get("cols") == [{"id": "count-A", "label": count_header[0], "type": "number"}])
        return [], [], []
    total, = totals
    require(len(total) == 1 and int(total[0]) == sum(bool(r[0]) for r in rows))
    region = "Auckland"
    regions = [region]
    records, skipped = [], []
    for i, row in enumerate(rows):
        if row == SUBHEADER:
            require(i > 0 and not any(rows[i-1][1:]) and i+1 < len(rows))
            continue
        name = row[0]
        if i+1 < len(rows) and rows[i+1] == SUBHEADER:
            require(not any(row[1:]) and name and "\ufffd" not in name and name not in regions)
            region = name
            regions.append(region)
            continue
        require("site name" not in name.casefold() and ADDRESS not in row)
        if not any(row[1:]):
            # A missing subheader and a site missing all details look alike.
            skipped.append(f"row {i+2} / {name} (site or region unclear)")
            region = None
            continue
        if len(row) != 4 or not name or not name.isprintable() or "\ufffd" in name:
            skipped.append(f"row {i+2} / {name or 'unknown site'}")
            continue
        _, lat, lon, address = row
        # The directory covers mainland NZ and nearby islands.
        records.append(dict(name=name, region=region, latitude=coordinate(lat, -48, -33),
                            longitude=coordinate(lon, 165, 179.99),
                            address=address if address and "\ufffd" not in address and address.isprintable() else None))
    require(records)
    return records, regions, skipped


def point(row):
    x, y = row["longitude"], row["latitude"]
    if x is None or y is None:
        return None
    return {"type": "Point", "coordinates": [x, y]}


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="part of a site name, region or street address")
    parser.add_argument("--region", help="exact region as listed")
    add_spatial_arguments(parser)
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE, OWNER)
    try:
        args = parser.parse_args(argv)
        for value in (args.region, args.search):
            if value is not None and not plain(value):
                raise InvalidInput("Supply a non-empty region or search term.")
        records, regions, skipped = parse(*fetch())
        if records and not skipped and args.region and plain(args.region) not in {plain(r) for r in regions}:
            raise InvalidInput("Unknown region. Choose from " + ", ".join(regions))
        hits, unmapped, no_address = [], [], []
        for row in records:
            if args.region and plain(args.region) != plain(row["region"]):
                continue  # An ambiguous region header is already in skipped.
            mapped = point(row) is not None
            if args.bbox and mapped:
                west, south, east, north = args.bbox
                if not (west <= row["longitude"] <= east and south <= row["latitude"] <= north):
                    continue
            if args.search and not any(plain(args.search) in plain(row[k]) for k in ("name", "region", "address")):
                if not row["address"]:
                    no_address.append(row["name"])
                continue
            if not mapped:
                unmapped.append(row["name"])
                if args.bbox:
                    continue
            if not row["address"]:
                no_address.append(row["name"])
            hits.append(row)
        meta = provenance(SOURCE, OWNER, licence="© Big Street Bikers. Directory reuse terms unknown.")
        partial = bool(unmapped or skipped or no_address)
        meta.update(data_url=CSV, directory_date=None, regions=regions, bbox=args.bbox,
                    total=len(records) + len(skipped), returned=len(hits), partial=partial, paging_complete=True,
                    skipped_count=len(skipped), skipped=skipped, no_match=not hits and not partial,
                    missing_points=unmapped, missing_addresses=no_address, crs="WGS84 decimal degrees",
                    scope="Published locations only. Update date, availability and charging status unknown.")
        if not records:
            meta["scope"] = "No sites listed. " + meta["scope"]
        elif not hits and partial:
            raise ValueError("No verified match in partial directory")
        if args.format == "geojson":
            return geojson_envelope([dict(type="Feature", properties=row, geometry=point(row)) for row in hits], meta)
        return result_envelope(hits, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (csv.Error, ValueError, RecursionError) as exc:
        return error_envelope(6, f"Cannot verify Locky Dock locations. {exc}", meta)


def main(argv):
    data = lookup(argv)
    if any(arg in ("--json", "--format", "--format=json", "--format=geojson") for arg in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(m["returned"], "of", m["total"], "sites.", m["scope"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
            if m["missing_points"]:
                print("Point unknown. Excluded from box searches.", *m["missing_points"])
            if m["missing_addresses"]:
                print("Address unknown.", *m["missing_addresses"])
        if m["no_match"]:
            print("No matching site.")
        for row in data["results"]:
            print(row["region"] or "region unknown", row["name"], row["address"] or "address unknown", sep=" | ")
        print(m["licence"], m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
