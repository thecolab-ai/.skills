#!/usr/bin/env python3
"""Read the Northern Territory fixed camera list."""
import argparse
from collections import Counter
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "nt.gov.au"
URL = f"https://{HOST}/driving/management/speed-cameras"
OWNER = "Northern Territory Government"
LICENCE = "Copyright Northern Territory Government. Reuse restricted."
NT = timezone(timedelta(hours=9, minutes=30))
WARNING = ("Fixed camera list only. The page modification date may be old. Current operation and "
           "road limits are unknown. No mobile locations. A missing result does not imply absence.")
WITHDRAWN = re.compile(r"<(?:s|strike|del)\b|\bhidden\b|display\s*:\s*none|line-through", re.I)


def normalise(value):
    return " ".join(value.casefold().replace("/", " ").split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def require(condition):
    if not condition:
        raise ValueError("incomplete or changed camera register")


def parse(page, now):
    # The CMS generation timestamp itself lives in a comment.
    stamp, = re.findall(r"Page generated: ([^\r\n]+)", page)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("<!--" not in page)
    require("<h1>Locations of speed and red light cameras</h1>" in page and "</html>" in page
            and not re.search(r"""rel=['"]next""", page))
    generated = datetime.strptime(stamp.strip(), "%d %B %Y %H:%M:%S").replace(tzinfo=NT)
    modified, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    edited = datetime.strptime(modified, "%Y-%m-%d %H:%M:%S")
    require(edited <= generated.replace(tzinfo=None) and -timedelta(minutes=5) <= now - generated <= timedelta(days=1))
    require(page.count("<table") == page.count("</table>") == 1)
    section = page.partition("<h2>Fixed camera locations</h2>")[2]
    table, = re.findall(r"<table\b.*?</table>", section, re.S)
    require(not WITHDRAWN.search(re.sub(r"<tbody>.*?</tbody>", "", table, flags=re.S)))
    header = re.findall(r'<th\b[^>]*id="([^"]+)"[^>]*>(.*?)</th>', table, re.S)
    require([clean(value) for _, value in header] == ["Camera location", "Description", "Speed limit", "Status"])
    keys = [key for key, _ in header]
    require(len(set(keys)) == 4)
    body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
    records = re.findall(r"<tr\b.*?</tr>", body, re.S)
    require(records and len(records) == body.count("<tr") == body.count("</tr>"))
    rows, skipped = [], []
    for index, record in enumerate(records, 1):
        cells = re.findall(r'<td\b[^>]*headers="([^"]+)"[^>]*>(.*?)</td>', record, re.S)
        values = [clean(raw) for _, raw in cells]
        label = (values[0] if values else "") or f"row {index}"
        location = re.fullmatch(r"(.+?)\s+\(([0-9]+)\)", label)
        if ("\ufffd" in record or not location or [key for key, _ in cells] != keys or record.count("<td") != 4
                or WITHDRAWN.search(record) or clean(record) != " ".join(v for v in values if v)):
            skipped.append(label)
            continue
        _, description, limit, state = values
        speed = re.fullmatch(r"([0-9]{1,3})\s*km/h", limit)
        if not speed and limit != "Red light only":
            skipped.append(label)
            continue
        rows.append(dict(camera_id=location[2], location=location[1], description=description or None,
                         speed_limit_text=limit, speed_limit_kmh=int(speed[1]) if speed else None,
                         published_status=state or None))
    counts = Counter(r["camera_id"] for r in rows)
    for row in rows:
        if counts[row["camera_id"]] > 1:
            skipped.append(f"duplicate camera {row['camera_id']} at {row['location']}")
    rows = [r for r in rows if counts[r["camera_id"]] == 1]
    require(rows)
    return edited.date().isoformat(), generated.isoformat(), rows, skipped


def lookup(args):
    road = normalise(args.road or "")
    if args.road is not None and (not road or not any(c.isalnum() for c in road)):
        raise Invalid("enter a road name")
    if args.id is not None and not re.fullmatch("[0-9]+", args.id):
        raise Invalid("camera ID must be digits")
    page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000)
    modified, generated, rows, skipped = parse(page, datetime.now(timezone.utc))
    selected = [r for r in rows if (not args.id or r["camera_id"] == args.id)
                and road in normalise(r["location"])]
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=modified)
    meta.update(page_generated=generated, total_parsed=len(rows), returned=len(selected), warning=WARNING,
                paging_complete=True, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                match="matched" if selected else ("unknown" if skipped else "no match"))
    return result_envelope(selected, meta)


def display(data):
    m = data["meta"]
    print(OWNER, URL, "| page modified", m["latest_data"], "| generated", m["page_generated"],
          "| retrieved", m["retrieved_at"])
    print(WARNING)
    print(m["returned"], "of", m["total_parsed"], "cameras", m["match"])
    if m["partial"]:
        print("Partial list. Skipped", m["skipped_count"], " | ".join(m["skipped"]))
    for r in data["results"]:
        print(r["camera_id"], r["location"], r["description"] or "direction unknown", r["speed_limit_text"],
              "listed status " + (r["published_status"] or "unknown"), sep=" | ")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    filters = parser.add_mutually_exclusive_group()
    filters.add_argument("--road")
    filters.add_argument("--id")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = str(exc) if code == 2 else "cannot verify camera table or dates"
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
