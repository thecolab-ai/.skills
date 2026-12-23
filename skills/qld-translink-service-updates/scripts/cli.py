#!/usr/bin/env python3
"""Read Queensland Translink's public service-notices feed."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://translink.com.au/service-updates/rss"
PUBLISHER = "Translink, State of Queensland"
LICENCE = "Copyright State of Queensland. Commercial use restricted. https://translink.com.au/legal/copyright"
AEST = timezone(timedelta(hours=10))
WARNING = ("Partial coverage. RSS can lag and omit services. Categories are as published, "
           "including expired notices. Check the linked notice for details.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def field(node, name):
    elements = node.findall(name)
    if len(elements) != 1 or len(elements[0]) or not (elements[0].text or "").strip():
        raise ValueError(f"Missing or changed RSS field: {name}")
    return elements[0].text.strip()


def parse_feed(xml, now):
    root = ET.fromstring(xml)
    channels = root.findall("channel")
    if root.tag != "rss" or len(channels) != 1:
        raise ValueError("Expected one RSS channel")
    channel = channels[0]
    if field(channel, "link") != SOURCE_URL.removesuffix("/rss"):
        raise ValueError("Unexpected RSS channel")
    if any(link.get("rel") == "next" for link in channel.findall("{*}link")):
        raise ValueError("Unexpected pagination in RSS feed")
    published = parsedate_to_datetime(field(channel, "pubDate"))
    if published.tzinfo is None:
        raise ValueError("Feed date has no time zone")
    age = now - published
    if not -timedelta(minutes=5) <= age <= timedelta(hours=6):
        raise ValueError(f"Stale or future RSS publication time: {published.isoformat()}")
    notices = []
    seen = set()
    for item in channel.findall("item"):
        link = field(item, "link")
        if not re.fullmatch(r"https://translink\.com\.au/updates/[0-9]+", link) or link in seen:
            raise ValueError("Unexpected or duplicate notice link")
        seen.add(link)
        categories = [(node.text or "").strip() for node in item.findall("category")]
        if len(categories) != 3 or categories[0] not in ("Current", "Upcoming") or not categories[1]:
            raise ValueError("Unexpected RSS categories")
        summary = field(item, "description")
        dates, label, services = summary.partition("Services:")
        if not label or not services.strip() or not re.search(r"\d{2}/\d{2}/\d{4}", dates):
            raise ValueError(f"Missing dates or services in {link}")
        row = dict(title=field(item, "title"), url=link, summary=summary,
                   source_category=categories[0], impact=categories[1],
                   region_text=categories[2] or None, services_shortened="..." in services or "…" in services)
        end = re.search(r"End date: (\d{2}/\d{2}/\d{4} \d{1,2}:\d{2} [AP]M)", dates)
        if end and datetime.strptime(end[1], "%d/%m/%Y %I:%M %p").replace(tzinfo=AEST) < now:
            row["warning"] = "Published end time has passed"
        notices.append(row)
    if not notices:
        raise ValueError("Empty feed. Service notices unknown")
    return published.isoformat(), notices


def lookup(args, meta):
    if args.text is not None and not args.text.strip():
        raise InputError("Supply non-empty notice text")
    body, _, final = nzfetch.fetch_bytes(SOURCE_URL, timeout=10)
    if final != SOURCE_URL:
        raise ValueError("Unexpected redirect from service notices RSS")
    now = datetime.now(timezone.utc)
    latest, records = parse_feed(body, now)
    meta.update(latest_data=latest, retrieved_at=now.isoformat().replace("+00:00", "Z"),
                notice_timezone="AEST (UTC+10)", feed_total=len(records),
                paging_complete=True, partial=True, warning=WARNING)
    if args.text:
        pattern = re.compile(r"(?<!\w)" + re.escape(args.text.strip()) + r"(?!\w)", re.I)
        records = [r for r in records if pattern.search(r["title"]) or
                   pattern.search(r["summary"].partition("Services:")[2])]
        if not records:
            raise InputError("No matching RSS text. Service state unknown")
    meta["matched"] = len(records)
    return result_envelope(records, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--text", help="word or phrase in title or listed services")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        data = lookup(parser.parse_args(argv), meta)
    except InputError as exc:
        data = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        data = error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, ET.ParseError, OverflowError, LookupError) as exc:
        data = error_envelope(6, f"Invalid Translink feed: {exc}", meta)

    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{PUBLISHER} {SOURCE_URL}\nPublished {meta['latest_data']} · retrieved {meta['retrieved_at']}")
        print(f"{meta['matched']} of {meta['feed_total']} notices · AEST (UTC+10)\n{WARNING}")
        for row in data["results"]:
            print(f"\n{row['title']} ({row['source_category']}, {row['impact']})")
            if "warning" in row:
                print(row["warning"])
            print(row["summary"], row["url"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
