#!/usr/bin/env python3
"""Read station locations and published schedules from Northland Waste."""
import argparse
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://northlandwaste.co.nz/help-and-contact/transferstations"
TERMS = "https://northlandwaste.co.nz/terms-and-conditions"
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
NEXT_PAGE = re.compile(r"""\brel\s*=\s*['"]?next\b""", re.I)
WITHDRAWN = re.compile(r"<(?:s|strike|del)\b|line-through|display\s*:\s*none|visibility\s*:\s*hidden"
                       r"|<[^>]*\shidden(?=[\s=>])", re.I)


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


def normalise(value):
    return plain(value)


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def directory(page):
    marker = "&quot;stations&quot;:"
    if page.count(marker) != 1 or "</html>" not in page or NEXT_PAGE.search(page):
        raise ValueError("Missing or incomplete station directory")
    records, _ = json.JSONDecoder().raw_decode(html.unescape(page.partition(marker)[2]).lstrip())
    links = re.findall(r'href="(/help-and-contact/transferstations/[^"]+)"', page)
    if not isinstance(records, list) or not records or len(links) != len(records) or len(set(links)) != len(links):
        raise ValueError("Station cards and map counts disagree")
    if not all(re.fullmatch(r"/help-and-contact/transferstations/[a-z0-9-]+", link) for link in links):
        raise ValueError("Invalid station link")
    # Use unmatched cards to name missing map records, never to guess their data.
    matched = {}
    for record in records:
        if not isinstance(record, dict) or not record.get("link"):
            continue
        link = record["link"]
        if link not in links or link in matched:
            raise ValueError("Station cards and map links disagree")
        matched[link] = record
    stations = []
    skipped = [link.rsplit("/", 1)[1] for link in links if link not in matched]
    for link, record in matched.items():
        slug = link.rsplit("/", 1)[1]
        name, address = record.get("title"), record.get("addressLabel")
        lat, lon = record.get("latitude"), record.get("longitude")
        if not (all(isinstance(s, str) and s.strip() and "\ufffd" not in s for s in (name, address))
                and all(isinstance(v, (int, float)) for v in (lat, lon))
                and -37 < lat < -34 and 172 < lon < 176):
            skipped.append(slug)
            continue
        stations.append(dict(name=name.strip(), address=address.strip(), slug=slug,
                             latitude=lat, longitude=lon, url=URL + "/" + slug))
    if not stations:
        raise ValueError("No verifiable station records")
    return stations, skipped


def cells(table, weekly, section, skipped):
    def visible(fragment):
        return "" if WITHDRAWN.search(fragment) else text(fragment)

    rows = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S):
        labels, hours = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        # A holiday table often puts two parallel lists in a single row.
        if weekly:
            pairs = [(visible(labels), visible(re.sub(r"<br\s*/?>", " / ", hours)))]
        else:
            columns = []
            for part in (labels, hours):
                items = re.findall(r"<p\b[^>]*>.*?</p>", part, re.S)
                if text(" ".join(items)) != text(part):
                    raise ValueError("Unexpected holiday text")
                columns.append([visible(item) for item in items])
            pairs = list(zip(*columns, strict=True))
        for day, value in pairs:
            day = day.rstrip(":").strip()
            if not day:
                raise ValueError("Missing day label")
            rows.append(dict(day=day, hours=value))
    if not rows or len(set(r["day"] for r in rows)) != len(rows):
        raise ValueError("Missing or duplicate days")
    if weekly and [r["day"] for r in rows] != DAYS:
        raise ValueError("Expected a complete week")
    verified = []
    for row in rows:
        if "\ufffd" in row["hours"] or not re.search(r"\d|closed", row["hours"], re.I):
            skipped.append(f"{section} / {row['day']}")
        else:
            verified.append(row)
    if not verified:
        raise ValueError("No verifiable hours")
    return verified


def material_text(cell):
    # Russell and Hakaru use different inline formatting for cubic metres.
    cell = re.sub(r"</?(?:em|span)\b[^>]*>", "", cell)
    cell = re.sub(r"m<sup>3((?:\s|&nbsp;)*)</sup>", r"m³\1", cell)
    return text(re.sub(r"<br\s*/?>", " / ", cell))


def material_table(table, skipped):
    """Keep minimum charges beside their item, even if a different item is unreadable."""
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if not rows or len(rows) != table.count("<tr") or "rowspan" in table:
        raise ValueError("Unverified materials table")
    entries, rejected = [], []
    keep = False
    for index, row in enumerate(rows):
        values = [material_text(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        invalid = len(values) != row.count("<td") or "\ufffd" in row or WITHDRAWN.search(row)
        if index == 0:
            if invalid or len(values) not in (1, 2) or not values[0] or "<strong>" not in row:
                raise ValueError("Missing materials heading")
            heading = values[0]
            if any(values[1:]):
                # Hakaru prints a single charge directly beside the category.
                if len(rows) != 1 or not re.match(r"\$\d", values[1]):
                    raise ValueError("Unexpected materials heading detail")
                entries.append(dict(item=heading, detail=values[1]))
            continue
        if not values or not values[0]:
            # Never attach a continuation to the wrong item or drop a minimum.
            if index == 1 or invalid or len(values) != 2 or not values[1]:
                raise ValueError("Unverified continuation")
            if keep:
                entries.append(dict(item=None, detail=values[1]))
            continue
        keep = not invalid and len(values) == 2 and bool(values[1])
        if keep:
            entries.append(dict(item=values[0], detail=values[1]))
        else:
            rejected.append(f"{heading} / {values[0]}")
    if not entries:
        raise ValueError("No verifiable items")
    skipped.extend(rejected)
    return dict(category=heading, entries=entries)


def schedules(page, name):
    titles = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if {text(title) for title in titles} != {name} or "</html>" not in page or NEXT_PAGE.search(page):
        raise ValueError("Wrong or incomplete station page")
    weekly, holidays, other_hours, skipped = [], [], [], []
    materials, unreadable = [], []
    sections = page.split('<div class="accordion-item"')[1:]
    for section in sections:
        heading, = re.findall(r'<h4 class="accordion-header[^>]*>(.*?)<button', section, re.S)
        label = text(heading)
        if not label:
            raise ValueError("Missing station section heading")
        key = plain(label)
        holiday = "holiday" in key
        if key in ("price", "pricing", "accepted recycling", "accepted rubbish & recycling"):
            target = materials
        elif re.search(r"\bsecond ?hand\b", key) and "hours" in key:
            target = other_hours
        elif holiday:
            target = holidays
        elif "opening hours" in key:
            target = weekly
        elif "hours" in key:
            target = other_hours
        else:
            skipped.append(label)
            continue
        bodies = re.findall(r'<div class="accordion-body">(.*?)</div>', section, re.S)
        body = bodies[0] if len(bodies) == 1 else ""
        parts = re.split(r"<table\b[^>]*>(.*?)</table>", body, flags=re.S)
        if "<div" in body or len(parts) < 3 or body.count("<table") != len(parts) // 2:
            if target is materials:
                skipped.append(label)
                unreadable.append(label)
                continue
            raise ValueError("Missing or incomplete hours table")
        for i in range(1, len(parts), 2):
            period = text(parts[i - 1]) or None
            if target is materials:
                try:
                    table = material_table(parts[i], unreadable)
                except ValueError:
                    unreadable.append(f"{label} / table {i // 2 + 1}")
                    continue
                materials.append(dict(section=label, preamble=period, **table))
            else:
                target.append(dict(section=label, period=period,
                                   entries=cells(parts[i], not holiday, label, unreadable)))
            if i == len(parts) - 2 and text(parts[-1]):
                target[-1]["note"] = text(parts[-1])
    if not weekly:
        raise ValueError("Missing opening hours")
    return dict(weekly=weekly, holidays=holidays or None, other_hours=other_hours, skipped_sections=skipped,
                materials=materials, skipped_details=unreadable)


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"northlandwaste.co.nz"}, timeout=20, max_bytes=2_000_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirected away from the requested page")
    return raw.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    stations = commands.add_parser("stations")
    stations.add_argument("query", nargs="?", help="part of a name or address")
    add_spatial_arguments(stations)
    hours = commands.add_parser("hours")
    hours.add_argument("slug", help="exact station slug from stations")
    for command in (stations, hours):
        command.add_argument("--json", action="store_true")
    url = URL

    def meta():
        return provenance(url, "Northland Waste", licence=f"Reuse licence unknown. {TERMS}")

    try:
        args = parser.parse_args(argv)
        if args.command == "hours" and not re.fullmatch("[a-z0-9-]+", args.slug):
            raise InputError("Use a station slug from stations")
        query = normalise(getattr(args, "query", None) or "")
        if getattr(args, "query", None) is not None and not query:
            raise InputError("Supply a non-empty station or address fragment")
        rows, skipped = directory(fetch(URL))
        info = dict(meta(), directory_total=len(rows) + len(skipped), paging_complete=True, latest_data=None,
                    partial=bool(skipped), skipped_count=len(skipped), skipped_stations=skipped,
                    warnings=["Undated listing. Freshness and current operation unknown."])
        if skipped:
            info["warnings"].append(f"Partial directory. Skipped {len(skipped)} stations: " + ", ".join(skipped))

        def no_match(message):
            if skipped:
                message = "No verified match. Status unknown. " + info["warnings"][-1]
            return error_envelope(6 if skipped else 2, message, dict(info, total=0))

        if args.command == "stations":
            west, south, east, north = args.bbox or (-180, -90, 180, 90)
            selected = [r for r in rows if (query in normalise(r["name"]) or query in normalise(r["address"]))
                        and west <= r["longitude"] <= east and south <= r["latitude"] <= north]
            if not selected:
                return no_match("No matching stations. Check the query and bounding box.")
            info["total"] = len(selected)
            if args.format == "geojson":
                return geojson_envelope([
                    dict(type="Feature", properties=r,
                         geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                    for r in selected], info)
            return result_envelope(selected, info)
        station = next((r for r in rows if r["slug"] == args.slug), None)
        if not station:
            return no_match("Unknown station slug. Use stations to list valid slugs.")
        url = station["url"]
        schedule = schedules(fetch(url), station["name"])
        info.update(directory_url=URL, directory_retrieved_at=info["retrieved_at"], total=1,
                    timezone="Pacific/Auckland", **meta())
        details = schedule["skipped_details"]
        info["skipped_detail_count"] = len(details)
        if details:
            info["partial"] = True
            info["warnings"].append(f"Skipped {len(details)} station details: " + ", ".join(details))
        info["warnings"].append("Unlisted holidays and periods are unknown. No year is inferred.")
        return result_envelope([dict(station, **schedule)], info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, RecursionError):
        return error_envelope(6, "Cannot verify the station listing or hours. Check the source page.", meta())


def main(argv):
    data = lookup(argv)
    error = data.get("error")
    if "--json" in argv or any(arg == "--format" or arg.startswith("--format=") for arg in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**info))
        print("{total} of {directory_total} listings".format(**info))
        for row in data["results"]:
            print("{slug} | {name} | {address} | {latitude}, {longitude}\n{url}".format(**row))
            if "weekly" in row:
                print(info["timezone"])
                for table in row["weekly"] + (row["holidays"] or []) + row["other_hours"]:
                    print(table["section"], table["period"] or "")
                    for entry in table["entries"]:
                        print(" ", entry["day"], entry["hours"])
                    if "note" in table:
                        print(table["note"])
                for table in row["materials"]:
                    print(table["section"], table["preamble"] or "", table["category"])
                    for entry in table["entries"]:
                        print(" ", entry["item"] or "", entry["detail"])
                    if table.get("note"):
                        print(table["note"])
                if row["skipped_sections"]:
                    print("Other sections not read:", ", ".join(row["skipped_sections"]))
                if not row["holidays"]:
                    print("Holiday hours unknown")
        for warning in info["warnings"]:
            print(warning)
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
