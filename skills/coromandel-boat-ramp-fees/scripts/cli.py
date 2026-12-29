#!/usr/bin/env python3
"""Canonical Python CLI for coromandel-boat-ramp-fees."""
from __future__ import annotations

import argparse
import html
import re
import unicodedata
from datetime import datetime
from pathlib import Path
import json
import sys

from provenance import error_envelope, provenance, result_envelope
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

SOURCE_URL = "https://www.tcdc.govt.nz/Facilities-and-Recreation/Boat-Ramps-Harbours-and-Wharves/Recreational-Boat-Ramps/Recreational-Boat-Ramp-and-Boat-Trailer-parking-fees"
PUBLISHER = "Thames-Coromandel District Council"
LICENCE = "Council copyright. Lawful personal non-commercial viewing only. See council terms."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


OVERVIEW = SOURCE_URL.rsplit("/", 1)[0]
NOTE = ("Council payment list only. Other ramps may have separate charges. "
        "Parking is in designated areas and space is not guaranteed. "
        "The change date is for the service overall. Individual fee dates, freshness and GST treatment unknown.")


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.tcdc.govt.nz"}, timeout=12, max_bytes=1500000)
    if final != url:
        raise ValueError("Unexpected council redirect")
    return body.decode("utf-8", "replace")


def place_key(value):
    value = re.sub(r"\brd\b\.?", "road", plain(value))
    return re.sub(r"\bboat ramp\b", "ramp", value)


def matches(term, area, name):
    if term in plain(area) or term in plain(name):
        return True
    # A slash separates two names for one ramp. Keep the published label intact.
    key = place_key(term)
    return any(key in place_key(alias + " Ramp") for alias in name.removesuffix(" Ramp").split("/"))


def content(page):
    blocks = re.findall(r"<!--normalTemplateStart-->(.*?)<!--normalTemplateEnd-->", page, re.S)
    if (len(blocks) != 1 or "</html>" not in page
            or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\bnext\b|next\b)|load\s+more""", page, re.I)
            or re.search(r"pagination", blocks[0], re.I)):
        raise ValueError("Incomplete or paginated council page")
    return blocks[0]


def change_date(page, today):
    dates = re.findall(r"fees and charges for this service increased from (\d+ [A-Za-z]+ \d{4})",
                       clean(content(page)))
    if len(dates) != 1:
        raise ValueError("Missing or repeated council fee change date")
    date = datetime.strptime(dates[0], "%d %B %Y").date()
    if date > today:
        raise ValueError("Future change date, present rates unknown")
    return date


def parse_fees(table, heading, skipped):
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(rows) != table.count("<tr") or len(rows) != table.count("</tr>") or not rows:
        raise ValueError("Incomplete permit fee table")
    fees, seen = {}, set()
    for i, row in enumerate(rows):
        cells = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if i == 0:
            if cells != ["Type", "Description", "Fee"] or row.count("<td") != 3:
                raise ValueError("Unexpected permit fee header")
            continue
        if not cells or cells[0] in seen:
            raise ValueError("Missing or repeated permit option")
        seen.add(cells[0])
        if (len(cells) != 3 or row.count("<td") != 3 or not all(cells) or "\ufffd" in row
                or re.search(r"<(?:s|strike|del)\b", row, re.I)
                or not re.fullmatch(r"\$\d+(?:\.\d{2})?", cells[2])):
            skipped.append(f"{heading} / {cells[0]}")
            continue
        name, description, amount = cells
        if ((name == "Combo launch & park" and "designated boat trailer parking areas" not in description)
                or (name == "Launch only" and "launch and retrieve your vessel only" not in description)):
            skipped.append(f"{heading} / {name}")
            continue
        fees[name] = amount
    if not fees or seen != {"Combo launch & park", "Launch only"}:
        raise ValueError("Missing or changed permit options")
    return fees


def parse(page):
    body = content(page)
    listing = re.findall(r"Council boat ramps that require payment:(?:</span>)?</h3>\s*<ul>(.*?)</ul>", body, re.S)
    if len(listing) != 1:
        raise ValueError("Missing or repeated payment list")
    items = re.findall(r"<li\b[^>]*>(.*?)</li>", listing[0], re.S)
    if len(items) != listing[0].count("<li"):
        raise ValueError("Incomplete area list")
    ramps, areas, skipped = [], set(), []
    for item in items:
        # A deletion can span multiple ramps or the area heading itself.
        if re.search(r"<(?:s|strike|del)\b", item, re.I):
            raise ValueError("Payment list contains withdrawn text")
        area, _, names = clean(item).partition(":")
        if not area or area in areas:
            raise ValueError("Missing or duplicate area")
        areas.add(area)
        for pos, name in enumerate(names.removesuffix(",").split(","), 1):
            name = name.strip()
            if not name.endswith(" Ramp") or "\ufffd" in name or (area, name) in ramps:
                skipped.append(f"{area} #{pos} {name}".strip())
                continue
            ramps.append((area, name))
    if not {"Thames", "Coromandel-Colville", "Mercury Bay", "Tairua-Pāuanui", "Whangamatā"} <= areas:
        raise ValueError("Missing paid ramp area")
    body = re.sub(r"<table\b[^>]*>\s*</table>", "", body)  # Empty CMS spacer
    tables = re.findall(r"(Annual permit options|Day pass options)(?:</\w+>)+\s*"
                        r"<table\b[^>]*>(.*?)</table>", body, re.S)
    if (len(tables) != 2 or body.count("<table") != 2
            or {k for k, _ in tables} != {"Annual permit options", "Day pass options"}):
        raise ValueError("Missing or changed permit tables")
    duration = re.findall(r"annual permit is valid for (\d+ months) from the date you purchase it", clean(body))
    if len(duration) != 1 or "cannot guarantee the availability of parking spaces" not in clean(body):
        raise ValueError("Missing permit duration or parking conditions")
    skipped_fees = []
    fees = {k: parse_fees(table, k, skipped_fees) for k, table in tables}
    return ramps, fees, duration[0], skipped, skipped_fees


def lookup(argv):
    parser = ArgumentParser(description="Coromandel council boat ramp charges", allow_abbrev=False)
    parser.add_argument("--place", help="part of a ramp or area name")
    parser.add_argument("--json", action="store_true")
    url = SOURCE_URL
    try:
        args = parser.parse_args(argv)
        term = plain(args.place or "")
        if args.place is not None and not term:
            raise InputError("Supply a place or omit --place")
        page = fetch_page(url)
        ramps, fees, duration, skipped, skipped_fees = parse(page)
        selected = [dict(area=a, ramp=n) for a, n in ramps if matches(term, a, n)]
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        meta.update(total=len(ramps) + len(skipped), returned=len(selected), paging_complete=True,
                    partial=bool(skipped or skipped_fees), skipped=skipped + skipped_fees,
                    skipped_count=len(skipped) + len(skipped_fees))
        if not selected:
            if skipped:
                return error_envelope(6, "Cannot verify ramp match. Charges unknown.", meta)
            raise InputError("No matching council payment listing. This does not imply free access.")
        url = OVERVIEW
        overview = fetch_page(url)
        date = change_date(overview, nztime.now().date())
        coverage = "day passes or annual boat ramp permits that apply across all Council's paying boat ramps."
        if coverage in clean(content(overview)):
            meta["pass_coverage"] = "Day passes and annual permits apply across all paid council ramps."
        if "licence plate of your launching vehicle (not your trailer)." in clean(content(page)):
            meta["permit_plate"] = "Permits use the launching vehicle licence plate."
        meta.update(currency="NZD", time_zone="Pacific/Auckland", service_fee_change=date.isoformat(),
                    change_source=OVERVIEW, fees=fees, annual_valid_from_purchase=duration, note=NOTE)
        return result_envelope(selected, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Council request failed: {exc}",
                              provenance(url, PUBLISHER, licence=LICENCE), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, str(exc)
    return error_envelope(code, message, provenance(url, PUBLISHER, licence=LICENCE))


def main(argv):
    payload = lookup(argv)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
        if payload["meta"].get("skipped"):
            print("PARTIAL. Skipped", payload["meta"]["skipped_count"], *payload["meta"]["skipped"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print("{publisher} | {returned} of {total} paid ramps | retrieved {retrieved_at}\n"
              "{source_url}\nService fee change {service_fee_change} NZ | {change_source}\n"
              "NZD | Annual validity from purchase {annual_valid_from_purchase}\n{note}".format(**meta))
        if meta["partial"]:
            print("PARTIAL. Skipped", meta["skipped_count"], *meta["skipped"])
        for key in ("pass_coverage", "permit_plate"):
            if key in meta:
                print(meta[key])
        for heading, fees in meta["fees"].items():
            print(heading, "|", " | ".join(f"{k} {v}" for k, v in fees.items()))
        for row in payload["results"]:
            print(row["area"], "|", row["ramp"])
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
