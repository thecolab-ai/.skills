#!/usr/bin/env python3
"""Find Radio Rhema or Life FM dial settings in New Zealand."""
import argparse
import html
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Rhema Media"
STATIONS = {"rhema": ("Radio Rhema", "https://www.rhema.co.nz/frequencies"),
            "life": ("Life FM", "https://www.lifefm.co.nz/frequencies")}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def key(value):
    folded = unicodedata.normalize("NFD", value.casefold()).replace("\u0304", "")
    return " ".join(re.findall(r"\w+", folded.replace("’", "").replace("'", "")))


def frequency(town, label, region):
    town, region = html.unescape(town).strip(), html.unescape(region).strip()
    match = re.fullmatch(r"(\d+(?:\.\d+)?) (AM|FM)(\*?)", label.strip())
    if not match or not key(town) or not key(region):
        raise ValueError("Invalid place, band or frequency")
    value, band, marker = match.groups()
    if band == "AM":
        if marker or not value.isdigit() or not 500 <= int(value) <= 1710:
            raise ValueError("Unexpected AM entry")
    elif not 87 <= float(value) <= 108:
        raise ValueError("Unexpected FM entry")
    return dict(place=town, region=region, band=band, frequency=float(value) if band == "FM" else int(value),
                unit="MHz" if band == "FM" else "kHz", dial_label=label.strip(),
                marked_low_power=bool(marker))


def rhema(page):
    _, start, section = page.partition('class="list"><!--[-->')
    section, end, footer = section.partition('<!--]--></div></div><div class="col-12 col-lg-8')
    if not start or not end or "low power FM" not in footer or "<title>Radio Rhema Frequencies</title>" not in page:
        raise ValueError("Missing Radio Rhema frequency list")
    items = re.findall(r'<div class="info"><h3 class="h6">([^<]+)<span>([^<]+)</span></h3>'
                       r'<p class="region">([^<]+)</p>', section)
    if len(items) != page.count('class="frequency-box"') or section.count('class="region"') != len(items):
        raise ValueError("Changed frequency card")
    return [frequency(*item) for item in items]


def life(page):
    _, start, section = page.partition(">North Island</h2>")
    section, end, _ = section.partition("Asterisks (*) indicate low-powered FM")
    if not start or not end or ">South Island</h2>" not in section or "<title>Life FM</title>" not in page:
        raise ValueError("Missing Life FM island lists")
    groups = re.findall(r'<h2 [^>]+>([^<]+)</h2><ul [^>]*>(.*?)</ul>', section, re.S)
    if len(groups) != section.count("<ul") or len(groups) + 1 != section.count("<h2"):
        raise ValueError("Changed Life FM region grouping")
    rows = []
    for region, group in groups:
        entries = re.findall(r"<li>([^<]+)<!-- -->: <!-- -->([^<]+)</li>", group)
        if not entries or len(entries) != group.count("<li"):
            raise ValueError("Changed Life FM frequency entry")
        rows.extend(frequency(place, value, region) for place, value in entries)
    if len(rows) != section.count("<li"):
        raise ValueError("Ungrouped Life FM frequency")
    return rows


def lookup(args):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("station", choices=STATIONS)
    filters = parser.add_mutually_exclusive_group()
    filters.add_argument("--place", help="exact town or advertised service area")
    filters.add_argument("--region", help="exact published region")
    parser.add_argument("--json", action="store_true")
    url = STATIONS["rhema"][1]
    try:
        opts = parser.parse_args(args)
        station, url = STATIONS[opts.station]
        if any(value is not None and not key(value) for value in (opts.place, opts.region)):
            raise InputError("Supply a place or region name")
        data, _, final = nzfetch.fetch_bytes(url, timeout=16, max_bytes=2_000_000,
                                              allowed_hosts={urlsplit(url).hostname}, expect_json=False)
        page = data.decode("utf-8")
        if final != url or "</footer>" not in page or re.search(r'rel="next"|[?&]page=\d', page):
            raise ValueError("Station page moved, incomplete or paged")
        rows = (rhema if opts.station == "rhema" else life)(page)
        if not rows or len(set((r["place"], r["region"], r["band"], r["frequency"]) for r in rows)) != len(rows):
            raise ValueError("Empty or repeated frequency entries")
        matches = rows
        if opts.region:
            matches = [r for r in rows if key(opts.region) == key(r["region"])]
        if opts.place:
            matches = [r for r in rows if key(opts.place) in
                       [key(p) for p in (r["place"], *r["place"].split("/"))]]
        if not matches:
            raise InputError("No matching entry. Check station, spelling and place vs region.")
        meta = provenance(url, OWNER)
        meta.update(station=station, returned=len(matches), total=len(rows), paging_complete=True,
                    source_date="Unknown. No update date on the directory.",
                    notice="Asterisk marks low-power FM. Reception and current transmission are unknown.")
        return result_envelope(matches, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Invalid station directory: {exc}", provenance(url, OWNER))


def main(args):
    data = lookup(args)
    meta = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{meta['station']} | {OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"Source date {meta['source_date']} {meta['notice']}")
        print(f"{meta['returned']} of {meta['total']} entries on one page. FM in MHz, AM in kHz.")
        for row in data["results"]:
            print(f"{row['place']} | {row['region']} | {row['dial_label']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
