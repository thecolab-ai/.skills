#!/usr/bin/env python3
"""Read the weekly Waitai Gym and aqua class timetables from Hamilton Pools."""
import unicodedata
from urllib.parse import urlsplit
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.hamiltonpools.co.nz/waitaigym"
OWNER = "Hamilton City Council"
RIGHTS = "© Hamilton City Council. All rights reserved."
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
LABEL = re.compile(r'<span class="timetable__label\s*([\w-]*)">([^<]*)</span>')
NOTE = ("Regular timetable only. Effective dates, cancellations, holiday changes and "
        "availability are unknown. Pool labels come from the aqua timetable key. "
        "Reformer Pilates times do not identify the mode or exact duration.")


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
    return " ".join(html.unescape(value).split())


def weekday(value):
    term = plain(value).removesuffix(".")
    return next((d for d in DAYS if term in (d.lower(), d[:3].lower())), term)


def class_key(name):
    return " ".join(plain(name).replace("&", " and ").split())


def unique(pairs):
    """Treat conflicting descriptions or key entries as unknown."""
    values = {}
    for key, value in pairs:
        values[key] = value if values.get(key, value) == value else None
    return values


def class_descriptions(body, rows):
    pairs = re.findall(
        r'<h3 class="gym-class__title[^"]*">([^<]+?) - [^<]+</h3>\s*'
        r'<div class="gym-class__content">(.*?)</div>', body, re.S)
    descriptions = unique((class_key(name), clean(re.sub("<[^>]+>", " ", content)))
                          for name, content in pairs)
    result = {}
    for row in rows:
        name = row["class_name"]
        description = descriptions.get(class_key(name))
        if description and "\ufffd" not in description:
            result[name] = description
    return result


def reformer_details(body):
    """The timetable does not say which of the two session types is scheduled."""
    descriptions = re.findall(
        r'<h3 class="gym-class__title[^"]*">Reformer Pilates[^<]*</h3>\s*<div[^>]*>(.*?)</div>',
        body, re.S | re.I)
    text = clean(re.sub("<[^>]+>", " ", descriptions[0])) if len(descriptions) == 1 else ""
    text = re.sub("[‑‐–]", "-", text.casefold())
    modes = {}
    for mode in ("instructor-led", "on-demand"):
        times = re.findall(rf"\b{mode} sessions \(([1-9]\d*) minutes\)", text)
        modes[mode.replace("-", "_")] = int(times[0]) if len(times) == 1 else None
    unstaffed = re.search(r"\bon-demand sessions \(\d+ minutes\) are unstaffed\b", text)
    return dict(session_mode=None, mode_duration_minutes=modes, on_demand_unstaffed=True if unstaffed else None)


def parse(body):
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    if (not body.rstrip().endswith("</html>")
            or re.search(r"""rel\s*=\s*['"]?next\b""", body, re.I)
            or f'rel="canonical" href="{URL}"' not in body):
        raise ValueError("Unexpected, paged or truncated Waitai Gym page")
    sections = re.findall(r'<section class="row timetable" id="([^"]+)">(.*?)</section>', body, re.S)
    groups = {"group-fitness": "Group Fitness", "aqua-class": "Aqua Class"}
    if sorted(key for key, _ in sections) != sorted(groups):
        raise ValueError("Expected group fitness and aqua timetables")
    durations = unique((class_key(name), int(minutes)) for name, minutes in re.findall(
        r'<h3 class="gym-class__title[^"]*">([^<]+?) - ([1-9]\d*) mins(?:\s*\([^<]*\))?\s*</h3>', body))
    pools = unique((colour, clean(pool)) for colour, pool in re.findall(
        r'<span class="timetable__key ([\w-]+)">([^<]+)</span>', body))
    reformer = reformer_details(body)
    rows, skipped, missing, empty = [], [], [], []
    for key, section in sections:
        group = groups[key]
        table, = re.findall(r'<table\b[^>]*>(.*?)</table>', section, re.S)
        lines = re.findall(r"<tr>(.*?)</tr>", table, re.S)
        outside = re.sub(r"<tr>.*?</tr>", "", table, flags=re.S)
        outside = re.sub(r"</?(?:thead|tbody|tfoot)\b[^>]*>", "", outside)
        if (not lines or len(lines) != table.count("<tr") or len(lines) != table.count("</tr>")
                or outside.strip()
                or re.search(r"(?:row|col)span\s*=", table, re.I)):
            raise ValueError(f"Unexpected table layout in {group}")
        headers = [clean(h) for h in re.findall("<th>(.*?)</th>", lines[0], re.S)]
        days = DAYS[:6 if key == "group-fitness" else 5]
        if headers != ["", *days] or re.sub(r"<th>.*?</th>", "", lines[0], flags=re.S).strip():
            raise ValueError(f"Weekday columns changed in {group}")
        before = len(skipped)
        for number, line in enumerate(lines[1:], 1):
            cells = re.findall(r"<td\b[^>]*>(.*?)</td>", line, re.S)
            start = clean(cells[0]) if cells else ""
            if (len(cells) != len(headers) or len(cells) != line.count("<td")
                    or line.count("</td>") != len(cells)
                    or re.sub(r"<td\b[^>]*>.*?</td>", "", line, flags=re.S).strip()
                    or "timetable__time" not in line or not re.fullmatch(r"(?:1[0-2]|[1-9]):[0-5]\d[ap]m", start)):
                skipped.append(f"{group} row {number}")
                continue
            for day, cell in zip(days, cells[1:]):
                where = f"{group} {day} {start}"
                labels = []
                for entry in re.split(r"<br\s*/?>", cell):
                    if clean(LABEL.sub("", entry)):
                        skipped.append(where)
                        continue
                    labels.extend(LABEL.findall(entry))
                for colour, raw in labels:
                    name = clean(raw)
                    name_key = class_key(name)
                    if not name_key or "\ufffd" in name:
                        skipped.append(where)
                        continue
                    duration = durations.get(name_key)
                    pool = pools.get(colour)
                    if pool and "\ufffd" in pool:
                        pool = None
                    row = dict(group=group, day=day, start=start, class_name=name,
                               duration_minutes=duration, pool=pool)
                    incomplete = not duration or (key == "aqua-class" and not pool)
                    if name_key == "reformer pilates":
                        row.update(reformer, heading_duration_minutes=duration, duration_minutes=None)
                        incomplete |= (None in reformer["mode_duration_minutes"].values()
                                       or reformer["on_demand_unstaffed"] is None)
                    if incomplete:
                        missing.append(f"{where} {name}")
                    rows.append(row)
        if not any(r["group"] == group for r in rows) and len(skipped) == before:
            if re.search(r"unavailable|unable to load|failed to load|access denied", section, re.I):
                raise ValueError(f"Unverified timetable in {group}")
            empty.append(group)
    if not rows and skipped:
        raise ValueError("No readable classes in either timetable")
    return rows, skipped, missing, empty


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--day", type=weekday, choices=DAYS, help="weekday or three-letter abbreviation")
    parser.add_argument("--class-name", type=class_key, help="exact timetable name, ignoring case")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.hamiltonpools.co.nz"}, timeout=15, max_bytes=300_000)
        target = urlsplit(final)
        if target.path.rstrip("/") != urlsplit(URL).path or target.query:
            raise ValueError("Redirect changed the timetable page")
        body = raw.decode("utf-8", "replace")
        rows, skipped, missing, empty = parse(body)
        total = len(rows)
        if args.class_name == "":
            raise Invalid("Supply a class name")
        if total and args.class_name is not None:
            rows = [r for r in rows if class_key(r["class_name"]) == args.class_name]
            if not rows:
                if skipped or empty:
                    raise ValueError("Class name cannot be verified on a partial timetable")
                raise Invalid("Unknown class name. Use the exact name from the full schedule.")
        if args.day:
            rows = [r for r in rows if r["day"] == args.day]
        meta = provenance(URL, OWNER, licence=RIGHTS)
        meta.update(time_zone="Pacific/Auckland", effective_date=None, total=total, returned=len(rows),
                    class_descriptions=class_descriptions(body, rows),
                    paging_complete=True, partial=bool(skipped or missing or empty), skipped=skipped,
                    skipped_count=len(skipped), incomplete_details=missing, warning=NOTE)
        if empty:
            meta["warning"] += " Blank timetable for " + ", ".join(empty) + ". Classes unknown."
        if not total:
            meta["warning"] += " No classes listed. Session availability unknown."
            return result_envelope([], meta)
        if not rows and (skipped or empty):
            raise ValueError("Missing timetable entries may match the filters")
        if not rows:
            meta["match"] = "no match in published timetable"
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify class timetable: {exc}", meta)


if __name__ == "__main__":
    result = lookup(sys.argv[1:])
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(result.get("error", {}).get("code", 0))
