#!/usr/bin/env python3
"""Read the Public Libraries of New Zealand national directory map."""
import unicodedata
import argparse
from datetime import datetime, timezone
import html
import re
import json
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

URL = "https://loveyourlibrary.org.nz/find-your-local-library"
SITEMAP = "https://loveyourlibrary.org.nz/sitemap.xml/sitemap/SilverStripe-CMS-Model-SiteTree/1"
HOST = "loveyourlibrary.org.nz"
OWNER = "Public Libraries of New Zealand"
RIGHTS = "© PLNZ and/or its suppliers. All rights reserved."
NOTE = ("Published map entries only. Page modification times are from the sitemap. "
        "Location verification dates, accuracy, current access and opening hours unknown. "
        "Mobile library points do not establish routes, stops or current locations.")
# HTML rel is a space-separated list of link types.
PAGING = re.compile(r"""(?<![\w-])rel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])|[?&](?:amp;)?page=|load more""", re.I)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000)
    target = urlsplit(final)
    source = urlsplit(url)
    if (target.scheme != source.scheme or target.hostname != source.hostname or target.query
            or target.path.removesuffix("/") != source.path.removesuffix("/")):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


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


def require(ok):
    if not ok:
        raise ValueError("Invalid directory")


def dates(xml, now):
    require("<!DOCTYPE" not in xml)
    root = ET.fromstring(xml)
    ns, _, tag = root.tag.rpartition("}")
    require(ns.endswith("/schemas/sitemap/0.9") and tag == "urlset")
    ns += "}"
    stamps = {}
    for item in root:
        require(item.tag == ns + "url")
        link = item.findtext(ns + "loc")
        if link == URL or link.startswith(URL + "/"):
            value = item.findtext(ns + "lastmod")
            require(link not in stamps)
            try:
                stamp = datetime.fromisoformat((value or "").replace("Z", "+00:00"))
                stamps[link] = value if stamp.tzinfo and stamp <= now else None
            except ValueError:
                stamps[link] = None
    require(stamps.get(URL))
    return stamps


def read_directory(page, xml, now):
    require(page.rstrip().endswith("</html>") and page.count('data-react-mount="search-map"') == 1)
    require(not PAGING.search(page))
    # Read only the public list on the map. No map tiles or directions requests.
    encoded, = re.findall(r'&quot;libraries&quot;:(\[[^"]*\])', page)
    entries = json.loads(html.unescape(encoded))
    require(isinstance(entries, list) and entries)
    stamps = dates(xml, now)
    updated = stamps.pop(URL)
    sites, ids, skipped = [], set(), []
    missing_links = 0
    for number, entry in enumerate(entries, 1):
        if not isinstance(entry, dict):
            entry = {}
        name = entry.get("title")
        label = name.strip() if isinstance(name, str) and name.strip() else f"Map entry {number}"
        link = entry.get("link")
        if not isinstance(link, str) or not re.fullmatch(r"/find-your-local-library/[a-z0-9-]+", link):
            missing_links += 1
            skipped.append(label)
            continue
        url = "https://" + HOST + link
        # A different set of URLs is a coverage failure, even if some pins look valid.
        require(url in stamps)
        modified = stamps.pop(url)
        try:
            ident = entry["id"]
            require(type(ident) is int and ident > 0 and ident not in ids)
            name, address = entry["title"].strip(), entry["address"].strip()
            require(modified and name and address and "\ufffd" not in name + address)
            lat, lon = entry["lat"], entry["lng"]
            require(type(lat) in (float, int) and type(lon) in (float, int))
            require(-48.5 <= lat <= -33 and (165 <= lon <= 180 or -180 <= lon <= -175))
        except (ValueError, KeyError, AttributeError):
            skipped.append(label)
            continue
        ids.add(ident)
        row = dict(library_id=ident, name=name, address=address, url=url, page_modified=modified)
        directions = entry.get("directions_link")
        if valid_directions(directions, lat, lon):
            row["directions_link"] = directions
        sites.append(dict(type="Feature", properties=row, geometry=dict(type="Point", coordinates=[lon, lat])))
    require(sites and len(stamps) == missing_links)
    return sites, updated, skipped


def valid_directions(link, lat, lon):
    """Only pass through the public map destination for this exact pin."""
    if not isinstance(link, str) or any(c.isspace() for c in link):
        return False
    try:
        target = urlsplit(link)
        if (target.scheme, target.netloc, target.path) != ("https", "www.google.com", "/maps/dir/"):
            return False
        query = parse_qs(target.query, strict_parsing=True, keep_blank_values=True)
        destination, = query.pop("destination")
        return (query == {"api": ["1"]} and "#" not in link
                and re.fullmatch(r"-?\d+(?:\.\d+)?,-?\d+(?:\.\d+)?", destination)
                and list(map(float, destination.split(","))) == [lat, lon])
    except (ValueError, KeyError):
        return False


def contains(value, term):
    value = plain(value)
    # Keep literal substring searches such as "Library &" and "& Service".
    return term in value or term.replace(" & ", " and ") in value.replace(" & ", " and ")


def matches(site, name, args):
    row = site["properties"]
    if not any(contains(row[key], name) for key in ("name", "address")):
        return False
    if args.bbox:
        west, south, east, north = args.bbox
        lon, lat = site["geometry"]["coordinates"]
        if not (west <= lon <= east and south <= lat <= north):
            return False
    return True


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--find", help="Part of the directory name or address")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    try:
        args = parser.parse_args(argv)
        term = plain(args.find) if args.find is not None else ""
        if args.find is not None and not term:
            raise InputError("Enter a nonblank name or address")
        sites, updated, skipped = read_directory(fetch_text(URL), fetch_text(SITEMAP), datetime.now(timezone.utc))
        found = [s for s in sites if matches(s, term, args)]
        meta = provenance(URL, OWNER, licence=RIGHTS, latest_data=updated)
        meta.update(total=len(found), directory_total=len(sites) + len(skipped), paging_complete=True, note=NOTE,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    latest_data_meaning="Directory page modification time from sitemap",
                    sitemap_url=SITEMAP, coordinates="WGS84 longitude, latitude (degrees)")
        if not found:
            if skipped:
                return error_envelope(6, "Incomplete map. Matches unknown. Skipped: " + ", ".join(skipped), meta)
            raise InputError("No matching map entries. Other library locations unknown.")
        if args.format == "geojson":
            return geojson_envelope(found, meta)
        return result_envelope([dict(f["properties"], geometry=f["geometry"]) for f in found], meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, ET.ParseError):
        return error_envelope(6, "Incomplete or changed library map or sitemap. Locations unknown.", provenance(URL, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv or any(a.split("=")[0] == "--format" for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {meta['total']} of {meta['directory_total']} listings | {meta['coordinates']}")
        print(RIGHTS, meta["note"])
        if meta["partial"]:
            print("Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        for row in data["results"]:
            print(row["name"], "|", row["address"], "|", row["geometry"]["coordinates"])
            print(row["url"], "page modified", row["page_modified"])
            if "directions_link" in row:
                print("Directions", row["directions_link"])
        print(URL, "page modified", meta["latest_data"], "retrieved", meta["retrieved_at"])
        print(SITEMAP)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
