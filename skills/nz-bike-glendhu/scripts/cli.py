#!/usr/bin/env python3
"""Read Bike Glendhu's published trail index and individual trail cards."""
import html
import argparse
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

URL = "https://bikeglendhu.co.nz/trails/"
ZONE = "Pacific/Auckland"
NOTE = ("Date belongs to the Park Report only. Trail Report heading can differ. Trail cards have "
        "no individual timestamp. Current access, hours and safety are unknown.")
LABEL = r'<li\b[^>]*data-trail-level="([^"]*)" data-slide-number="(\d+)" data-status="([^"]*)"[^>]*>(.*?)</li>'
HEADING = r'<h3\b[^>]*\btrial-slider__heading\b[^>]*>(.*?)</h3>'


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(unescape(re.sub("<[^>]+>", " ", text)).split())


def fold(name):
    name = unicodedata.normalize("NFD", name).casefold().replace("’", "'")
    return "".join(c for c in name if not unicodedata.combining(c)).strip()


def field(pattern, body):
    values = re.findall(pattern, body, re.S)
    if len(values) != 1 or not clean(values[0]):
        raise ValueError("Missing or repeated trail report field")
    return clean(values[0])


def report(page, today):
    date_label = field(r">Park Report</h2>\s*</div>\s*<p[^>]*>(.*?)</p>", page)
    day = datetime.strptime(date_label, "%d/%m/%Y").date()
    age = (today - day).days
    if age < 0:
        raise ValueError("Park Report date is in the future")
    headline = field(r">Trail Report</p>\s*(?:<div\b[^>]*>\s*)+<p>(.*?)</p>", page)
    summary = {}
    for key in ("Park status", "Lower mountain", "Upper mountain", "Trails Open"):
        summary[key] = field(">" + key + r"</p>\s*<[^>]+park-status__value[^>]*>([^<>]+)<", page)
    note = f"Park Report is {age} days old. Trail status may be outdated. " + NOTE if age > 2 else NOTE
    return dict(latest_data=day.isoformat(), park_report=summary, trail_report_heading=headline,
                time_zone=ZONE, note=note)


def parse(page, today):
    if not page.strip().endswith("</html>") or "\ufffd" in page:
        raise ValueError("Incomplete trail list")
    empty_page.no_next_page(page)
    meta = report(page, today)
    entries = re.findall(LABEL, page, re.S)
    cards = re.split(HEADING, page, flags=re.S)
    count = len(entries)
    if (not count or page.count("data-slide-number=") != count or len(cards) != 2 * count + 1
            or len(re.findall(r"<li\b[^>]*trail-ul__trail-li\b", page)) != count):
        raise ValueError("Incomplete trail list or cards")
    rows, missing = [], []
    for i, (grade, pos, label, index) in enumerate(entries):
        title = clean(cards[i * 2 + 1])
        body = cards[i * 2 + 2]
        name = title.removeprefix(f"{i+1}. ").strip()
        level = field(r'<p\b[^>]*trial-slider__grade\b[^>]*>(.*?)</p>', body)
        items = [clean(x) for x in re.findall(r'<p\b[^>]*trial-slider__item\b[^>]*>(.*?)</p>', body, re.S)]
        if (pos != str(i) or not name or title != f"{i+1}. {name}" or grade != level
                or not re.fullmatch(r"[A-Za-z ]+ - Grade [1-6]", level) or label not in ("Open", "Closed")
                or clean(index) != title + (" Closed" if label == "Closed" else "")
                or [x for x in items if x.startswith("Status")] != [f"Status / {label}"]):
            raise ValueError("Unknown or conflicting trail label, number or grade")
        def measurement(key, pattern):
            values = [x.removeprefix(key + " / ") for x in items if x.startswith(key + " /")]
            if len(values) == 1 and re.fullmatch(pattern, values[0]):
                return values[0]
            missing.append(f"{name} ({key})")
            return None

        length = measurement("Length", r"\d+(?:\.\d+)?k?m")
        segment = r"[0-9]+m (?:climb|descent)"
        elevation = measurement("Elevation", segment + "(?:, " + segment + ")?")
        rows.append(dict(number=i+1, name=name, grade=level, label=label, length=length, elevation=elevation))
    opened = sum(row["label"] == "Open" for row in rows)
    if (meta["park_report"]["Trails Open"] != f"{opened}/{count}"
            or len({fold(r["name"]) for r in rows}) != count):
        raise ValueError("Trail count disagrees with Park Report or names repeat")
    meta["partial"] = bool(missing)
    if missing:
        meta["note"] += f" Unknown measurements ({len(missing)}): {', '.join(missing)}."
    return meta, rows


def read(argv):
    meta = provenance(URL, "Bike Glendhu")
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--name", help="part of a trail name, ignoring case and macrons")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        if args.name is not None and not plain(args.name):
            raise InputError("Supply a nonblank trail name")
        page = nzfetch.fetch_text(URL, allowed_hosts={"bikeglendhu.co.nz"}, timeout=20, max_bytes=1_500_000, same_page=True)
        details, rows = parse(page, datetime.now(NZ).date())
        meta.update(details, total=len(rows), paging_complete=True)
        if args.name:
            rows = [r for r in rows if plain(args.name) in plain(r["name"])]
        if not rows:
            raise InputError("No matching Bike Glendhu trail. Access unknown.")
        meta["returned"] = len(rows)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        blocked = isinstance(exc, nzfetch.Blocked)
        message = str(exc) + (". Site may require a home connection." if blocked else "")
        return error_envelope(4 if blocked else 5, message, meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Invalid Bike Glendhu data: {exc}", meta)


def main(argv):
    data = read(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"Bike Glendhu | {URL} | retrieved {meta['retrieved_at']}")
        print(f"Park Report {meta['latest_data']} {ZONE} | Trail Report {meta['trail_report_heading']}")
        print(" | ".join(f"{key}={value}" for key, value in meta["park_report"].items()))
        print(f"{meta['returned']} of {meta['total']} trails | {meta['note']}")
        for row in data["results"]:
            print(" | ".join(str(x) if x is not None else "unknown" for x in row.values()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
