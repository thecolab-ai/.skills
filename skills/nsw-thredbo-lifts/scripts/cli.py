#!/usr/bin/env python3
"""Read the status boards on Thredbo's seasonal lifts and trails page."""
import argparse
from datetime import datetime, timedelta, timezone
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.thredbo.com.au/conditions/lifts-trails/"
OWNER = "Thredbo Resort"
ZONE = "Australia/Sydney"
SCOPE = ("Reported labels at the stated update only. Hours are schedules. "
         "Current access unknown. Planned closure table excluded.")
BLOCK = '<div class="status-block">'
LABEL = re.compile(r'<div class="status-label"[^>]*?title="([^"]*)"[^>]*>\s*<img [^>]*?alt="([^"]+)"')


class LabelCount(HTMLParser):
    """Count label containers independently of the expected tooltip/icon markup."""

    def __init__(self):
        super().__init__()
        self.count = 0

    def handle_starttag(self, tag, attrs):
        if "status-label" in (dict(attrs).get("class") or "").split():
            self.count += 1


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(unescape(re.sub("<[^>]+>", " ", text)).split())


def field(row, name):
    values = re.findall(r'<div class="' + name + r'">(.*?)</div>', row, re.S)
    if len(values) > 1:
        raise ValueError(f"Duplicate {name}")
    return clean(values[0]) if values else None


def parse(html, now):
    if "</html>" not in html or "\ufffd" in html or 'rel="next"' in html:
        raise ValueError("Incomplete or unexpected report")
    zone = ZoneInfo(ZONE)
    sections = re.split(r'<h6 class="block-title">(.*?)</h6>', html, flags=re.S)
    records = []
    seen = set()
    for title, body in zip(sections[1::2], sections[2::2]):
        if BLOCK not in body and 'class="status-list-block' not in body:
            continue
        heading = clean(title)
        stamp = field(body, "update-info")
        if not heading or not stamp or BLOCK not in body:
            raise ValueError("Missing report heading, update time or rows")
        local = datetime.strptime(stamp, "Updated at %d %B %Y, %I:%M %p").replace(tzinfo=zone)
        age = now - local.astimezone(timezone.utc)
        if not -timedelta(minutes=5) <= age <= timedelta(days=1):
            raise ValueError(f"{heading} report is over 24 hours old or in the future")
        for block in body.split(BLOCK)[1:]:
            name = field(block, "name")
            if not name or (heading, name) in seen:
                raise ValueError("Missing or repeated entry")
            seen.add((heading, name))
            labels = []
            for tooltip, icon in LABEL.findall(block):
                labels.append({"label": clean(icon), "tooltip": clean(tooltip) or None})
            counter = LabelCount()
            counter.feed(block)
            counter.close()
            if (not labels or len(labels) != counter.count or not all(item["label"] for item in labels)
                    or len(labels) != len(re.findall(r"<img\b", block))):
                raise ValueError(f"Missing status for {name}")
            records.append(dict(section=heading, name=name, labels=labels, hours=field(block, "working-hours"),
                                note=field(block, "extra-note") or None, updated=local.isoformat()))
    if (not records or len(records) != html.count(BLOCK) or len(records) != html.count('<div class="name">')
            or len(records) != html.count('class="labels-wrap"')):
        raise ValueError("Missing or inconsistent status rows")
    return records


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="part of a lift, trail or facility name")
    parser.add_argument("--section", help="full seasonal board heading")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER)
    try:
        args = parser.parse_args(argv)
        if any(s is not None and not s.strip() for s in (args.name, args.section)):
            raise InputError("Use nonblank filters")
        html = nzfetch.fetch_text(URL, timeout=10, allowed_hosts={"www.thredbo.com.au"}, max_bytes=3_000_000)
        meta = provenance(URL, OWNER)
        rows = parse(html, datetime.now(timezone.utc))
        sections = list(dict.fromkeys(r["section"] for r in rows))
        matches = [r for r in rows if (not args.name or args.name.strip().casefold() in r["name"].casefold())
                   and (not args.section or args.section.strip().casefold() == r["section"].casefold())]
        meta.update(sections=sections, listed=len(rows), returned=len(matches), paging_complete=True,
                    latest_data=max(r["updated"] for r in rows), timezone=ZONE, scope=SCOPE)
        if not matches:
            raise InputError("No matching listing. Access unknown. Sections include " + ", ".join(sections))
        data = result_envelope(matches, meta)
    except InputError as exc:
        data = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        data = error_envelope(3, "Missing Australia/Sydney time zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        data = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        data = error_envelope(6, f"Unusable resort report. {exc}", meta)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
        print(f"{len(matches)} of {len(rows)} entries on one page · {ZONE} · {SCOPE}")
        for row in matches:
            print(row["section"], row["updated"], row["name"], sep=" · ")
            for item in row["labels"]:
                tooltip = item["tooltip"]
                if tooltip and tooltip.casefold() not in item["label"].casefold():
                    print(f"  {item['label']} ({tooltip})")
                else:
                    print("  ", item["label"])
            if row["hours"] or row["note"]:
                print("  ", row["hours"] or "", row["note"] or "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
