#!/usr/bin/env python3
"""Read the Northern Territory highway rest stop tables."""
import unicodedata
import argparse
from collections import Counter
import html
import json
import re
import sys
from urllib.parse import urlsplit
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "nt.gov.au"
URL = f"https://{HOST}/driving/safety/road-rest-stops-in-nt"
OWNER = "Northern Territory Government"
LICENCE = "Copyright Northern Territory Government. Reuse restricted."
NT = timezone(timedelta(hours=9, minutes=30))
ROUTES = [
    ("stuart", "Darwin to Katherine"),
    ("stuart", "Katherine to Tennant Creek"),
    ("stuart", "Tennant Creek to Alice Springs"),
    ("stuart", "Alice Springs to the South Australian border"),
    ("barkly", "Barkly Highway"),
    ("victoria", "Victoria Highway"),
]
WARNING = ("Page modification date may be old. Distances in km are quoted by direction and can conflict. "
           "Current closures, facilities, water safety and camping permissions are unknown. "
           "Missing facilities or stops do not imply absence.")
WITHDRAWN = re.compile(r"<(?:s|strike|del|template)\b|<[^>]*\bhidden\b|display\s*:\s*none|line-through|\ufffd", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def normalise(value):
    return " ".join(re.sub(r"['’‘ʼ.]", "", value.casefold()).replace("/", " ").split())


def matches_stop(stop, name):
    listed = plain(normalise(name))
    return stop in listed or re.sub(r"\bmount\b", "mt", stop) in re.sub(r"\bmount\b", "mt", listed)


def highway_key(value):
    return re.sub(r" (?:highway|hwy)$", "", plain(value))


def facility_key(value):
    return re.sub(r"\b(toilet|shelter|barbecue|table)s\b", r"\1", plain(value))


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def require(condition):
    if not condition:
        raise ValueError("incomplete or changed rest stop tables")


def read_table(table, highway, section):
    body, = re.findall(r"<tbody\b[^>]*>(.*?)</tbody>", table, re.S | re.I)
    chunks = re.split(r"(<tr\b.*?</tr\s*>)", body, flags=re.I | re.S)
    records = chunks[1::2]
    require(len(records) == len(re.findall(r"<tr\b", body, re.I)) == len(re.findall(r"</tr\s*>", body, re.I)))
    require(len(records) >= 1 and not WITHDRAWN.search(table.replace(body, "")) and not WITHDRAWN.search(records[0]))
    header = re.findall(r'<th\b[^>]*id="([^"]+)"[^>]*>(.*?)</th>', records[0], re.S | re.I)
    require([clean(value) for _, value in header] == ["Rest stop", "Distance", "Facilities"])
    keys = [key for key, _ in header]
    require(len(set(keys)) == 3)
    rows, skipped = [], []
    for pos, gap in enumerate(chunks[::2]):
        if clean(gap) or re.search(r"<t[dh]\b", gap, re.I):
            skipped.append(f"{section} outside row {pos}: {clean(gap)}")
    for pos, row in enumerate(records[1:], 1):
        cells = re.findall(r'<td\b[^>]*headers="([^"]+)"[^>]*>(.*?)</td>', row, re.S | re.I)
        values = [clean(raw) for _, raw in cells]
        name = values[0] if values else ""
        if (len(cells) not in (2, 3) or [k for k, _ in cells] != keys[:len(cells)]
                or row.lower().count("<td") != len(cells) or WITHDRAWN.search(row) or not name
                or clean(row) != " ".join(v for v in values if v)
                or not re.search(r"\d\s*km\b", values[1], re.I)):
            label = clean(re.split("</td>", row, maxsplit=1, flags=re.I)[0]) or name
            skipped.append(f"{section} row {pos} {label}")
            continue
        distances = [clean(s) for s in re.split(r"<br\s*/?>", cells[1][1], flags=re.I) if clean(s)]
        facilities = []
        if len(cells) == 3 and values[2]:
            facilities = [clean(s) for s in re.split(r"</li>", cells[2][1], flags=re.I) if clean(s)]
        rows.append(dict(highway=highway.title() + " Highway", section=section, stop=name,
                         distance_text=distances, facilities_and_notes=facilities or None))
    counts = Counter(normalise(r["stop"]) for r in rows)
    for r in rows:
        if counts[normalise(r["stop"])] > 1:
            skipped.append(f"{section} duplicate {r['stop']}")
    return [r for r in rows if counts[normalise(r["stop"])] == 1], skipped


def parse(page, now):
    stamp, = re.findall(r"Page generated: ([^\r\n]+)", page)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("<!--" not in page and "</html>" in page and not re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I))
    generated = datetime.strptime(stamp.strip(), "%d %B %Y %H:%M:%S").replace(tzinfo=NT)
    modified, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    edited = datetime.strptime(modified, "%Y-%m-%d %H:%M:%S")
    require(edited <= generated.replace(tzinfo=None) and -timedelta(minutes=5) <= now - generated)
    main, = re.findall(r"<h1>Road rest stops in NT</h1>(.*?)<h2>Contact</h2>", page, re.S)
    main = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", main, flags=re.I | re.S)
    parts = re.split(r"(<table\b.*?</table>)", main, flags=re.S | re.I)
    # A facility can be temporarily unavailable while the directory is online.
    require(not re.search(r"temporarily unavailable|unable to load|service unavailable|under maintenance",
                          clean(" ".join(parts[::2])), re.I))
    require(len(parts) == len(ROUTES) * 2 + 1 and not clean(parts[-1]))
    require(main.lower().count("<table") == main.lower().count("</table>") == len(ROUTES))
    rows, skipped, empty = [], [], []
    for i, (highway, section) in enumerate(ROUTES):
        headings = parts[i * 2]
        require(not WITHDRAWN.search(headings))
        title, = re.findall(r"<h3\b[^>]*>(.*?)</h3>", headings, re.S)
        require(clean(title) == section)
        if i in (0, 4):
            require(("<h2>Stuart Highway</h2>" if i == 0 else "<h2>Other highways</h2>") in headings)
        else:
            require(clean(headings) == section)
        stops, errors = read_table(parts[i * 2 + 1], highway, section)
        if not stops and not errors:
            empty.append(section)
        rows.extend(stops)
        skipped.extend(errors)
    require(rows)
    return edited.date().isoformat(), generated.isoformat(), rows, skipped, empty


def lookup(args):
    stop = plain(normalise(args.stop or ""))
    facility = getattr(args, "facility", None)
    if facility is not None and not any(c.isalnum() for c in facility):
        raise Invalid("enter facility or note text")
    if args.stop is not None and not any(c.isalnum() for c in stop):
        raise Invalid("enter a stop name")
    body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000,
                                         expect_json=False)
    target = urlsplit(final)
    require(target.scheme == "https" and target.hostname == HOST and target.port in (None, 443)
            and target.path.rstrip("/") == urlsplit(URL).path and not target.query)
    page = body.decode("utf-8")
    now = datetime.now(timezone.utc)
    modified, generated, rows, skipped, empty = parse(page, now)
    selected = [r for r in rows if (not args.highway or plain(r["highway"]) == args.highway + " highway")
                and matches_stop(stop, r["stop"])
                and (not facility or any(facility in facility_key(note) for note in r["facilities_and_notes"] or []))]
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=modified)
    meta.update(page_generated=generated, total_parsed=len(rows), returned=len(selected), warning=WARNING,
                paging_complete=True, partial=bool(skipped or empty), skipped_count=len(skipped), skipped=skipped,
                match="matched" if selected else ("unknown" if skipped or empty else "no match"))
    if empty:
        meta["warning"] += " No rest stops listed for " + ", ".join(empty) + ". Facilities unknown."
    if facility:
        meta["warning"] += " Facility search matches listed text including restrictions and exclusions."
    if now - datetime.fromisoformat(generated) > timedelta(days=1):
        meta["warning"] += " Page generated over a day ago."
    if meta["match"] == "unknown":
        return error_envelope(6, "Cannot rule out matches in incomplete rest stop tables.", meta)
    return result_envelope(selected, meta)


def display(data):
    m = data["meta"]
    print(OWNER, URL, "| page modified", m["latest_data"], "| generated", m["page_generated"],
          "| retrieved", m["retrieved_at"])
    print(m["warning"])
    print(m["returned"], "of", m["total_parsed"], "rest stops", m["match"])
    if m["partial"]:
        print("Partial list. Skipped", m["skipped_count"], " | ".join(m["skipped"]))
    for r in data["results"]:
        print(r["highway"], r["section"], r["stop"], sep=" | ")
        print("Distance:", " | ".join(r["distance_text"]))
        print("Facilities:", " | ".join(r["facilities_and_notes"] or ["unknown"]))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--highway", type=highway_key, choices=sorted({h for h, _ in ROUTES}))
    parser.add_argument("--stop")
    parser.add_argument("--facility", type=facility_key, help="Substring of a listed facility or note, including exclusions")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = str(exc) if code == 2 else "cannot verify rest stop tables or dates"
        if code in (4, 5):
            message = f"network error: {exc}"
        data = error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
