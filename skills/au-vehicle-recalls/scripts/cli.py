#!/usr/bin/env python3
"""Read the Australian Vehicle Recalls RSS window or one official REC notice."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.vehiclerecalls.gov.au/recalls/"
FEED = ROOT + "browse-all-recalls/feed"
OWNER = "Australian Government Vehicle Recalls"
TERMS = "© Commonwealth of Australia. Department copyright terms apply."
NUMBER = re.compile(r"REC-[0-9]{6}")
CAVEAT = "Partial register coverage. Feed freshness, individual vehicle applicability and repair status unknown."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def arguments(argv):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    recent = commands.add_parser("recent", help="one RSS window", allow_abbrev=False)
    recent.add_argument("--title", help="case-insensitive substring, filtered locally")
    recent.add_argument("--limit", type=int, default=10, help="1–50, default 10")
    notice = commands.add_parser("notice", help="one published recall", allow_abbrev=False)
    notice.add_argument("number", type=str.upper, help="REC- followed by six digits")
    for command in (recent, notice):
        command.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "recent":
        if not 1 <= args.limit <= 50 or (args.title is not None and not args.title.strip()):
            raise InputError("use a non-empty title and a limit of 1–50")
    elif not NUMBER.fullmatch(args.number):
        raise InputError("expected REC- and six digits")
    return args


def parse_feed(text, args, meta):
    if "<!DOCTYPE" in text.upper():
        raise ValueError("unexpected document type")
    root = ET.fromstring(text)
    channel = root.find("channel")
    if (root.tag != "rss" or channel is None or channel.findtext("title") != "Vehicle Recalls - Latest Recalls"
            or len(root.findall("channel")) != 1):
        raise ValueError("unexpected RSS channel")
    items = channel.findall("item")
    if not items or channel.find("{*}link[@rel='next']") is not None:
        raise ValueError("empty or unexpectedly paginated feed")
    records = {}
    for item in items:
        number = item.findtext("guid", "").strip()
        link = item.findtext("link", "").strip()
        title = item.findtext("title", "").strip()
        if (not NUMBER.fullmatch(number) or link != ROOT + number.lower() or not title or number in records):
            raise ValueError("missing, mismatched or duplicate RSS entry")
        stamp = parsedate_to_datetime(item.findtext("pubDate", ""))
        if stamp.tzinfo is None or stamp > datetime.now(timezone.utc):
            raise ValueError("invalid feed publication time")
        records[number] = dict(number=number, title=title, published=stamp.isoformat(), url=link)
    meta.update(latest_data=max(records.values(), key=lambda r: datetime.fromisoformat(r["published"]))["published"],
                feed_count=len(items), paging_complete=False, register_total=None)
    rows = [r for r in records.values() if (args.title or "").strip().casefold() in r["title"].casefold()]
    meta.update(total_matches=len(rows), truncated=len(rows) > args.limit)
    if not rows:
        raise InputError("No matching title in this RSS window. Other notices may exist.")
    return rows[:args.limit]


# Only extract selected published fields. Ignore contacts and VIN attachments.
FIELDS = {"id": "number", "campaign-number": "campaign", "original-publish-date": "original_published",
          "make": "make", "models": "model", "date-ranges": "year_range",
          "affected-units": "affected_units", "defect": "defect", "hazard": "hazard"}


class Notice(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = {}
        self.stack = []
        self.field = None
        self.item = None
        self.complete = False

    def handle_starttag(self, tag, attrs):
        if tag == "br" and self.item is not None:
            self.item.append(" ")
        if tag != "div":
            return
        classes = dict(attrs).get("class", "").split()
        self.stack.append((self.field, self.item))
        for name in classes:
            if name.startswith("field--name-field-r-"):
                self.field = FIELDS.get(name.removeprefix("field--name-field-r-"))
        if self.field and "field__item" in classes:
            self.item = []

    def handle_data(self, text):
        if self.item is not None:
            self.item.append(text)

    def handle_endtag(self, tag):
        if tag == "html":
            self.complete = True
        if tag != "div" or not self.stack:
            return
        field, item = self.stack.pop()
        if self.item is not item:
            value = " ".join("".join(self.item).split())
            if not value:
                raise ValueError("empty notice field")
            self.values.setdefault(self.field, []).append(value)
        self.field, self.item = field, item


def parse_notice(text, number, meta):
    page = Notice()
    page.feed(text)
    page.close()
    fields = page.values
    if not page.complete or page.stack or fields.get("number") != [number]:
        raise ValueError("incomplete page or recall number mismatch")
    for field in ("original_published", "affected_units", "defect", "hazard"):
        if not fields.get(field):
            raise ValueError(f"missing notice field {field}")
    row = {key: " | ".join(values) for key, values in fields.items()}
    for key in ("campaign", "make", "model", "year_range"):
        row.setdefault(key, None)
    date = datetime.strptime(row["original_published"], "%d %B %Y").date()
    if date > datetime.now(timezone(timedelta(hours=11))).date():
        raise ValueError("future original publication date")
    row["original_published"] = date.isoformat()
    if not re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+", row["affected_units"]):
        raise ValueError("unrecognised affected unit count")
    row["affected_units"] = int(row["affected_units"].replace(",", ""))
    meta.update(latest_data=date.isoformat(), total_matches=1, paging_complete=True, truncated=False)
    return [row]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv
    url = ROOT
    meta = provenance(url, OWNER)
    retry = None
    try:
        args = arguments(argv)
        url = FEED if args.command == "recent" else ROOT + args.number.lower()
        text = nzfetch.fetch_text(url, timeout=10, max_bytes=2_000_000, allowed_hosts={"www.vehiclerecalls.gov.au"})
        if "\ufffd" in text:
            raise ValueError("invalid encoding")
        meta = provenance(url, OWNER, licence=TERMS)
        meta.update(scope=CAVEAT)
        rows = parse_feed(text, args, meta) if args.command == "recent" else parse_notice(text, args.number, meta)
        meta.update(returned=len(rows))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        meta = provenance(url, OWNER)
        retry = exc.retry_after
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = f"source request failed: {exc}"
    except (ValueError, TypeError, ET.ParseError, OverflowError, IndexError) as exc:
        code, message = 6, f"unusable recall data: {exc}"
    else:
        if machine:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"{OWNER} · {TERMS}\n{url} · retrieved {meta['retrieved_at']}\n{CAVEAT}")
            if args.command == "recent":
                print(f"{len(rows)} of {meta['total_matches']} matches in {meta['feed_count']} feed items."
                      f" Newest feed publication {meta['latest_data']}")
                for r in rows:
                    print(f"{r['published']} {r['number']} {r['title']}\n  {r['url']}")
            else:
                for key, value in rows[0].items():
                    print(f"{key.replace('_', ' ').capitalize()}  {value if value is not None else 'unknown'}")
        return 0
    if machine:
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
    else:
        print(f"{message} ({meta['source_url']}, retrieved {meta['retrieved_at']})", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
