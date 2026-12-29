#!/usr/bin/env python3
"""Read listed federal representatives and senators from OpenAustralia."""
import argparse
import html
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://data.openaustralia.org.au/members/"
OWNER = "OpenAustralia Foundation"
LICENCE = "CC BY-SA 2.5"
FILES = {"house": "representatives.xml", "senate": "senators.xml"}
STATES = {"NSW": "NSW", "VIC": "Victoria", "QLD": "Queensland", "WA": "WA",
          "SA": "SA", "TAS": "Tasmania", "ACT": "ACT", "NT": "NT"}
FULL_NAMES = {"NSW": "New South Wales", "WA": "Western Australia", "SA": "South Australia",
              "ACT": "Australian Capital Territory", "NT": "Northern Territory"}
SEATS = {name: 2 if abbr in ("ACT", "NT") else 12 for abbr, name in STATES.items()}
HOUSE_SEATS = 150
NOTE = ("Community roster. Changes or vacancies may be missing. Entry dates can reflect a party change. "
        "File modification dates do not establish when membership was verified.")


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


def modified(index, filename, today):
    next_link = r"""<(?:a|link)\b[^>]*\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?:\s|["'])|next(?=[\s>]))"""
    page_link = r"""<(?:a|link)\b[^>]*\shref\s*=\s*["']?[^"'<>\s]*[?&]page=\d+"""
    if re.search(next_link, index, re.I) or re.search(page_link, html.unescape(index), re.I):
        raise ValueError("Unexpected pagination in source page")
    link = re.escape(f'<a href="{filename}">{filename}</a>')
    stamp, = re.findall(link + r"\s+(\d{4}-\d{2}-\d{2}) \d\d:\d\d\s", index)
    day = date.fromisoformat(stamp)
    # The index has no zone and its local day can be ahead of UTC.
    if day > today + timedelta(days=1):
        raise ValueError(f"Future directory listing for {filename}: {stamp}")
    return day


def required(node, key):
    value = node.get(key, "").strip()
    if not value or "\ufffd" in value:
        raise ValueError(f"Invalid member field {key}")
    return value


def parse(body, chamber, stamp):
    if b"<!DOCTYPE" in body or b"<!ENTITY" in body:
        raise ValueError("Unexpected XML declarations")
    root = ET.fromstring(body)
    if root.tag != "members" or any("next" in n.get("rel", "").casefold().split() for n in root.iter()):
        raise ValueError("Unexpected member directory")
    house = "representatives" if chamber == "house" else "senate"
    seen = {}
    skipped = 0
    issues = []
    for number, entry in enumerate(root, 1):
        label = f"Record {number} ({entry.get('division') or 'unknown division'})"
        try:
            if entry.tag != "member":
                raise ValueError(f"Unexpected member element {entry.tag}")
            if required(entry, "house") != house:
                raise ValueError("Wrong chamber")
            current = required(entry, "towhy") == "still_in_office"
            if current != (required(entry, "todate") == "9999-12-31"):
                raise ValueError("Inconsistent end of membership")
            if not current:
                continue
            key = required(entry, "id")
            division = required(entry, "division")
            if chamber == "senate" and division not in SEATS:
                raise ValueError("Unknown Senate division")
            since = date.fromisoformat(required(entry, "fromdate"))
            if since > stamp:
                raise ValueError("Future membership")
            name = required(entry, "firstname") + " " + required(entry, "lastname")
            reason = entry.get("fromwhy", "").strip()
            missing_reason = not reason or "\ufffd" in reason
            row = dict(name=name, division=division, party=required(entry, "party"),
                       entry_from=since.isoformat(), entry_reason="unknown" if missing_reason else reason)
            if key in seen and seen[key] == row:
                raise ValueError("Repeated record")
        except ValueError as exc:
            skipped += 1
            issues.append(f"{label} skipped. {exc}")
            continue
        if key in seen:
            raise ValueError("Conflicting records for one member ID")
        if missing_reason:
            issues.append(f"{label} has an unknown entry reason (fromwhy).")
        seen[key] = row
    if not seen:
        raise ValueError("No usable open entries in the roster")
    return list(seen.values()), skipped, issues


def coverage_warnings(rows, chamber):
    warnings = []
    if chamber == "house":
        if len(rows) > HOUSE_SEATS or len({plain(r["division"]) for r in rows}) != len(rows):
            raise ValueError("Duplicate electorate or too many House entries")
        if len(rows) < HOUSE_SEATS:
            warnings.append(f"House lists {len(rows)} of {HOUSE_SEATS} expected seats. "
                            "Possible vacancy or incomplete roster.")
    else:
        areas = Counter(r["division"] for r in rows)
        if any(count > SEATS.get(area, 0) for area, count in areas.items()):
            raise ValueError("Unknown Senate division or too many senators")
        for area, expected in SEATS.items():
            if areas[area] < expected:
                warnings.append(f"{area} lists {areas[area]} of {expected} expected senators. "
                                "Possible vacancy or incomplete roster.")
    return warnings


def senate_area(value):
    term = plain(value)
    for code, label in STATES.items():
        if term in (code.casefold(), plain(FULL_NAMES.get(code, label))):
            return label
    raise InputError("Supply a state or territory name or abbreviation: " + ", ".join(STATES))


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="chamber", required=True)
    for chamber in FILES:
        cmd = sub.add_parser(chamber, allow_abbrev=False)
        if chamber == "senate":
            cmd.add_argument("area", help="state or territory name or abbreviation")
        else:
            cmd.add_argument("area", help="exact federal electorate name")
        cmd.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        area = senate_area(args.area) if args.chamber == "senate" else args.area.strip()
        if not plain(area):
            raise InputError("Supply the electorate name")
        filename = FILES[args.chamber]
        url += filename
        opts = dict(allowed_hosts={"data.openaustralia.org.au"}, timeout=14, max_bytes=1_000_000)
        today = datetime.now(timezone.utc).date()
        body, _, final = nzfetch.fetch_bytes(ROOT, **opts)
        if final != ROOT:
            raise ValueError("Unexpected member directory redirect")
        stamp = modified(body.decode("utf-8"), filename, today)
        body, _, final = nzfetch.fetch_bytes(url, **opts)
        if final != url:
            raise ValueError("Unexpected member roster redirect")
        rows, skipped, issues = parse(body, args.chamber, stamp)
        matches = [r for r in rows if plain(r["division"]) == plain(area)]
        warnings = coverage_warnings(rows, args.chamber)
        if issues:
            warnings.append(f"Records affected: {len(issues)}. Skipped: {skipped}.")
            warnings.extend(issues)
        if (today - stamp).days > 90:
            warnings.append("File modification date is over 90 days old. Membership may be out of date.")
    except (ValueError, LookupError, ET.ParseError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp.isoformat())
    meta.update(latest_data_meaning="File modification date in directory, timezone unspecified",
                directory=ROOT, total=len(rows), returned=len(matches), chamber=args.chamber,
                affected=len(issues), skipped=skipped, paging_complete=True,
                partial=bool(warnings), warnings=warnings, note=NOTE)
    if not matches and (skipped or args.chamber == "senate"):
        return error_envelope(6, "No verified match in incomplete roster. Representation unknown.", meta)
    if not matches and args.chamber == "house":
        return error_envelope(2, "No matching electorate in the checked roster. Representation unknown", meta)
    return result_envelope(matches, meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        for warning in data["meta"].get("warnings", []):
            print(f"Warning: {warning}", file=sys.stderr)
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {LICENCE} | {meta['source_url']}")
        print(f"File modified {meta['latest_data']}, retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total']} listed in {meta['chamber']}. {NOTE}")
        for warning in meta["warnings"]:
            print(f"Warning: {warning}")
        for row in data["results"]:
            print(f"{row['division']} | {row['name']} | {row['party']} | "
                  f"entry from {row['entry_from']} ({row['entry_reason']})")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
