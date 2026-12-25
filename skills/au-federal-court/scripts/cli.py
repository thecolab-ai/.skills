#!/usr/bin/env python3
"""Find judgments in the Federal Court of Australia RSS feed."""
import html
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Federal Court of Australia"
HOST = "www.judgments.fedcourt.gov.au"
URL = f"https://{HOST}/rss/fca-judgments"
ROOT = f"https://{HOST}/judgments/Judgments/fca"
CITE = re.compile(r"\[([0-9]{4})\]\s+(FCAFC|FCA)\s+([1-9][0-9]{0,5})$")
NOTE = ("RSS publication times only. Decision dates and coverage outside this feed are unknown. "
        "Check linked judgments before citing.")


class InputError(ValueError):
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


def text(item, name, optional=False):
    found = item.findall(name)
    if len(found) != 1 or len(found[0]):
        raise ValueError(f"Expected one plain RSS {name}")
    value = found[0].text or ""
    if not value.strip() and not optional:
        raise ValueError(f"Empty RSS {name}")
    return value


def parse(body, now):
    if re.search(r"<!DOCTYPE|<!ENTITY|\ufffd", body):
        raise ValueError("Unexpected RSS declaration or encoding")
    feed = ET.fromstring(body)
    if (feed.tag != "rss" or len(feed.findall("channel")) != 1
            or feed.findtext("channel/title") != "Judgments RSS"):
        raise ValueError("Unexpected Court feed")
    channel = feed.find("channel")
    channel_fields = {
        "title", "link", "description", "language", "copyright", "managingEditor", "webMaster",
        "pubDate", "lastBuildDate", "category", "generator", "docs", "cloud", "ttl", "image",
        "rating", "textInput", "skipHours", "skipDays", "item", "{http://www.w3.org/2005/Atom}link",
    }
    if (len(feed) != 1 or any(node.tag not in channel_fields or node.get("rel") == "next" for node in channel)):
        raise ValueError("Unexpected RSS element or additional page")
    about = text(channel, "description")
    if feed.get("version") != "2.0" or not text(channel, "link").strip().startswith(f"https://{HOST}/"):
        raise ValueError("Incomplete Court feed heading")
    if any((part or "").strip() for part in (feed.text, channel.text, channel.tail, *(node.tail for node in channel))):
        raise ValueError("Unexpected text between Court feed entries")
    rows = []
    seen = set()
    for item in channel.findall("item"):
        title = text(item, "title")
        match = CITE.search(title.strip())
        if not match:
            raise ValueError("Unrecognised Court citation")
        year, court, number = match.groups()
        citation = f"[{year}] {court} {number}"
        level = "full" if court == "FCAFC" else "single"
        link = text(item, "link")
        expected = f"{ROOT}/{level}/{year}/{year}{court.lower()}{number.zfill(4)}"
        if link != expected or text(item, "guid") != link or citation in seen:
            raise ValueError("Duplicate citation or inconsistent judgment link")
        seen.add(citation)
        published = parsedate_to_datetime(text(item, "pubDate"))
        if published.tzinfo is None or published > now + timedelta(minutes=10):
            raise ValueError("Missing time offset or future publication")
        description = text(item, "description", optional=True).strip()
        rows.append(dict(title=title, citation=citation, court=court, url=link,
                         published_at=published.isoformat(), description=description))
    if empty_page.FAILURE.search(about):
        raise ValueError("The feed reports a loading problem")
    if not rows:
        raise ValueError("The feed has no judgments and does not say that there are none")
    rows.sort(key=lambda r: datetime.fromisoformat(r["published_at"]), reverse=True)
    age = now - datetime.fromisoformat(rows[0]["published_at"])
    return rows, age


def fold(value):
    return " ".join(value.casefold().split())


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--citation", help='exact neutral citation, e.g. "[2026] FCA 2058"')
    group.add_argument("--search", help="text in title or RSS description")
    parser.add_argument("--court", type=str.upper, choices=("FCA", "FCAFC"))
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if not 1 <= args.limit <= 100 or args.offset < 0:
            raise InputError("Limit must be 1 to 100 and offset nonnegative")
        term = plain(args.search)
        if args.search is not None and not term:
            raise InputError("Supply nonblank search text")
        citation = fold(args.citation or "").upper()
        if args.citation is not None and (not CITE.fullmatch(citation) or args.court):
            raise InputError('Use a citation such as "[2026] FCAFC 169" without --court')
        body = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=30, max_bytes=8_000_000, same_page=True)
        rows, age = parse(body, datetime.now(timezone.utc))
        scope = [r for r in rows if not args.court or args.court == r["court"]]
        missing = sum(not r["description"] for r in scope)
        matches = []
        for row in scope:
            description = row.pop("description")
            if citation and citation != row["citation"]:
                continue
            if term:
                fields = [k for k, v in (("title", row["title"]), ("description", description))
                          if term in plain(v)]
                if not fields:
                    continue
                row["matched_in"] = fields
            matches.append(row)
        if citation and not matches:
            raise InputError("Citation absent from this RSS snapshot. Other coverage unknown.")
        if not matches:
            blank = f" Blank descriptions not searched: {missing}." if term and missing else ""
            raise InputError("No matching judgment in this RSS snapshot. Other coverage unknown." + blank)
        if args.offset and args.offset >= len(matches):
            raise InputError(f"Offset outside {len(matches)} matches in this feed")
    except (ValueError, OverflowError, ET.ParseError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))

    selected = matches[args.offset:args.offset + args.limit]
    end = args.offset + len(selected)
    note = NOTE
    if age > timedelta(days=14):
        note += " Latest feed entry is over 14 days old."
    if term and missing:
        note += f" Partial search coverage, {missing} descriptions blank in scope."
    meta = provenance(URL, OWNER, latest_data=rows[0]["published_at"])
    meta.update(total=len(rows), oldest_publication=rows[-1]["published_at"], matched=len(matches),
                in_scope=len(scope), missing_descriptions=missing, returned=len(selected),
                offset=args.offset, next_offset=end if end < len(matches) else None,
                paging_complete=len(selected) == len(matches), note=note)
    return result_envelope(selected, meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(f"{OWNER} | {URL} | retrieved {m['retrieved_at']}")
        print(f"{m['total']} feed entries")
        if m["total"]:
            print(f"{m['oldest_publication']} to {m['latest_data']}")
        print(f"{m['returned']} of {m['matched']} matches from offset {m['offset']}, "
              f"next offset {m['next_offset'] or 'none'}. {m['note']}")
        for r in data["results"]:
            print(f"\n{r['title']}\nPublished {r['published_at']} | {r['url']}")
            if r.get("matched_in"):
                print("Matched in", ", ".join(r["matched_in"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
