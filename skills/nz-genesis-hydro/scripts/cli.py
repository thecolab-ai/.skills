#!/usr/bin/env python3
"""Read Genesis Energy’s public power scheme monitoring summary."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import xml.etree.ElementTree as ET
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
from nztime import NZ
import nzfetch  # noqa: E402

URL = "https://gesakentico.blob.core.windows.net/genesis/WebGraphs/SummaryTable.xml"
ZONE = "Pacific/Auckland"
SCHEMES = {
    "Tongariro": {"Rainfall": 6, "Flow": 11, "Reduced Level": 2},
    "Waikaremoana": {"Rainfall": 1, "Flow": 1, "Reduced Level": 2},
    "Tekapo": {"Spill Flow": 1, "Reduced Level": 1},
}
GROUPS = {
    "Rainfall": ("rain", "mm", {"Rainfall"}),
    "Flow": ("flow", "m³/s", {"Flow", "Total Flow [Flow]"}),
    "Spill Flow": ("spill", "m³/s", {"Flow"}),
    "Reduced Level": ("level", "m", {"Reduced Level", "Stage MASL"}),
}
NOTE = ("Pacific/Auckland assumed from local timestamps. Genesis gives no offset. "
        "Level datum unknown unless marked Stage MASL. General information only. "
        "Hydro operations can change flows. No safety assessment or forecast. Excludes turbidity.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c)).strip()


def stamp(text, zone):
    # The source sometimes omits the clock entirely. Never substitute midnight.
    match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})(?: (\d{1,2}):(\d\d):(\d\d) ([ap])\.m\.)?", text)
    if not match:
        raise ValueError("Changed Genesis timestamp")
    day, month, year, hour, minute, second, meridiem = match.groups()
    base = datetime(int(year), int(month), int(day))
    if hour is None:
        return base.date().isoformat(), None
    if not 1 <= int(hour) <= 12:
        raise ValueError("Invalid 12-hour clock")
    local = base.replace(hour=int(hour) % 12 + (12 if meridiem == "p" else 0),
                         minute=int(minute), second=int(second), tzinfo=zone)
    if local.utcoffset() != local.replace(fold=1).utcoffset():
        return local.replace(tzinfo=None).isoformat(), None
    return local.isoformat(), local.astimezone(timezone.utc)


def number(value):
    if not re.fullmatch(r"\d{0,6}\.\d{1,5}", value):
        raise ValueError("Absent or changed hydro value")
    return float(value)


def parse(blob, now):
    root = ET.fromstring(blob)
    if root.tag != "Hilltop" or root.attrib or b"<!" in blob:
        raise ValueError("Unexpected or paged summary")
    rows, seen, counts = [], set(), Counter()
    zone = NZ
    local_day = now.astimezone(zone).date()
    for item in root:
        if item.tag != "Summary":
            raise ValueError("Changed summary structure")

        def field(key):
            matches = item.findall(key)
            if len(matches) != 1 or not (matches[0].text or "").strip() or len(matches[0]):
                raise ValueError("Missing or repeated " + key)
            return matches[0].text.strip()

        site, scheme, group, measurement = map(field, ("Site", "Region", "GroupID", "Measurement"))
        if group == measurement == "Turbidity":
            continue
        kind, unit, expected = GROUPS[group]
        key = (scheme, fold(site), kind)
        if key in seen or measurement not in expected:
            raise ValueError("Duplicate or unknown measurement")
        seen.add(key)
        counts[scheme, group] += 1
        value, seven = number(field("LastHour")), number(field("Day7Max"))
        at, instant = stamp(field("At"), zone)
        if instant is None:
            freshness = "unknown time or UTC offset"
            if at[:10] != local_day.isoformat():
                freshness = "unknown time and non-current date"
        elif not -timedelta(minutes=5) <= now - instant <= timedelta(minutes=90):
            freshness = "stale or future reading"
        else:
            freshness = "within 90 minutes"
        row = dict(scheme=scheme, site=site, kind=kind, measurement=measurement, unit=unit,
                   last_hour=value, measured_at=at, freshness=freshness)
        if kind == "rain":
            row["seven_day_total"] = seven
        else:
            peak, peak_utc = stamp(field("Day7DateOfMax"), zone)
            if (peak_utc and instant and not -timedelta(minutes=5) <= instant - peak_utc <= timedelta(days=7, hours=2)):
                raise ValueError("Inconsistent peak time")
            row.update(seven_day_max=seven, maximum_at=peak)
        rows.append(row)
    expected_counts = {(s, g): n for s, groups in SCHEMES.items() for g, n in groups.items()}
    if counts != expected_counts:
        raise ValueError("Incomplete or changed Genesis station groups")
    return rows


def read(argv):
    meta = provenance(URL, "Genesis Energy")
    meta.update(note=NOTE, assumed_timezone=ZONE)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--scheme", choices=[s.lower() for s in SCHEMES])
        parser.add_argument("--kind", choices=[item[0] for item in GROUPS.values()])
        parser.add_argument("--site", help="site name substring, ignores case and macrons")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        if args.site is not None and not plain(args.site):
            raise InputError("Supply a nonblank site")
        blob, _, _ = nzfetch.fetch_bytes(URL, allowed_hosts={"gesakentico.blob.core.windows.net"},
                                         timeout=15, max_bytes=100_000)
        rows = parse(blob, datetime.now(timezone.utc))
        selected = [r for r in rows if (not args.scheme or args.scheme == r["scheme"].lower())
                    and (not args.kind or args.kind == r["kind"])
                    and (not args.site or plain(args.site) in plain(r["site"]))]
        if not selected:
            raise InputError("No matching Genesis site and measurement")
        uncertain = sum(r["freshness"] != "within 90 minutes" for r in selected)
        meta.update(total=len(rows), returned=len(selected), paging_complete=True,
                    unknown_or_stale=uncertain, data_time_field="measured_at")
        if uncertain:
            meta["warning"] = "Some readings are stale, future or have unknown age. Do not present them as current."
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, ET.ParseError, OverflowError) as exc:
        return error_envelope(6, f"Invalid Genesis summary: {exc}", meta)


def main(argv):
    data = read(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"Genesis Energy | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total']} measurements | {NOTE}")
        if "warning" in meta:
            print(meta["warning"])
        for row in data["results"]:
            print(" | ".join(f"{key}={value}" for key, value in row.items()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
