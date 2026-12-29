#!/usr/bin/env python3
"""Read today's Kupu o te Rā or a recent entry using NZ calendar dates."""
import argparse
from datetime import date, datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime

URL = "https://kupu.maori.nz/feed.xml"
OWNER = "Kupu o te Rā"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def field(node, name):
    child, = node.findall(name)
    if len(child) or not (child.text or "").strip() or "\ufffd" in child.text:
        raise ValueError(f"Invalid {name}")
    return child.text.strip()


def published(node, name):
    utc = datetime.strptime(field(node, name), "%a, %d %b %Y %H:%M:%S GMT").replace(tzinfo=timezone.utc)
    return utc.astimezone(nztime.NZ)


def parse(raw, now):
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise ValueError("Unexpected XML declarations")
    root = ET.fromstring(raw)
    channel, = root.findall("channel")
    if (root.tag != "rss" or field(channel, "title") != OWNER or field(channel, "language") != "mi"
            or field(channel, "link") != "https://kupu.maori.nz/"
            or any(tag.get("rel") == "next" for tag in channel)):
        raise ValueError("Unexpected or paginated feed")
    built = published(channel, "lastBuildDate")
    if built > now + timedelta(minutes=5):
        raise ValueError("Future feed timestamp")
    rows = []
    previous = None
    for item in channel.findall("item"):
        stamp = published(item, "pubDate")
        day = stamp.date()
        if stamp > built or day > now.date() or (previous and previous - day != timedelta(days=1)):
            raise ValueError("Unexpected or missing publication date")
        previous = day
        link = field(item, "link")
        if not re.fullmatch(r"https://kupu\.maori\.nz/ShowKupu\.aspx\?kupu=[1-9]\d*", link):
            raise ValueError("Invalid lesson link")
        word = field(item, "title")
        entry = re.match(r"<p>([^<>]+)</p>", field(item, "description"))
        if not entry:
            raise ValueError("Missing short meaning")
        head, _, meaning = html.unescape(entry[1]).partition(":")
        if head.strip() != word or not meaning.strip():
            raise ValueError("Mismatched word or meaning")
        rows.append(dict(date_nz=day.isoformat(), published_nz=stamp.isoformat(), kupu=word,
                         meaning=meaning.strip(), lesson_url=link))
    if not rows:
        raise ValueError("No dated kupu in feed")
    return rows, built


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--date", help="Recent NZ date YYYY-MM-DD (default today)")
    options.add_argument("--recent", action="store_true", help="All dated items in the current feed")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        args = parser.parse_args(argv)
        requested = None
        if args.date is not None:
            try:
                requested = date.fromisoformat(args.date)
                if requested.isoformat() != args.date:
                    raise ValueError
            except ValueError:
                raise Invalid("Enter an NZ date using YYYY-MM-DD") from None
        raw, _, _ = nzfetch.fetch_bytes(URL, allowed_hosts={"kupu.maori.nz"}, timeout=12, max_bytes=250000, same_page=True)
        now = nztime.now()
        rows, built = parse(raw, now)
        latest, earliest = rows[0]["date_nz"], rows[-1]["date_nz"]
        stale = latest != now.date().isoformat()
        target = (requested or now.date()).isoformat()
        if stale and target == now.date().isoformat() and not args.recent:
            raise ValueError(f"Today's word unavailable. Latest NZ date is {latest}")
        matches = rows if args.recent else [r for r in rows if r["date_nz"] == target]
        if not matches:
            raise Invalid(f"No entry for {target}. Feed covers {earliest} to {latest} NZ dates")
        meta = provenance(URL, OWNER, licence="Copyright kupu.maori.nz", latest_data=latest)
        note = "Feed lacks today's NZ entry. " if stale else ""
        note += "Recent RSS window only. Short meanings as published. See each lesson for context."
        meta.update(total=len(rows), returned=len(matches), paging_complete=True, earliest_date_nz=earliest,
                    as_of_nz=now.date().isoformat(), feed_built_nz=built.isoformat(), stale=stale, warning=note)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError, ET.ParseError, OverflowError) as exc:
        code, message = 6, f"Cannot verify Kupu o te Rā feed: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("{returned} of {total} | NZ dates {earliest_date_nz} to {latest_data} | today {as_of_nz}".format(**meta))
        print(meta["warning"])
        for row in data["results"]:
            print(row["date_nz"], row["kupu"], row["meaning"], row["lesson_url"], sep=" — ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
