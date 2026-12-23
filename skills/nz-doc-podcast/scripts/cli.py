#!/usr/bin/env python3
"""Find episodes in the DOC Sounds of Science public RSS feed."""
import argparse
import html
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SOURCE = "https://feeds.blubrry.com/feeds/doc_sounds_of_science.xml"
OWNER = "Department of Conservation"
PODCAST = "{https://podcastindex.org/namespace/1.0}"
ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def normalise(value):
    return " ".join(unicodedata.normalize("NFD", value.casefold()).replace("\u0304", "").split())


def field(node, tag):
    items = node.findall(tag)
    if len(items) != 1 or not (items[0].text or "").strip():
        raise ValueError(f"Missing or duplicated {tag}")
    return items[0].text.strip()


def link(value, hosts):
    parts = urlsplit(value)
    if parts.scheme != "https" or parts.netloc not in hosts or not parts.path:
        raise ValueError("Unexpected episode link")
    return value


def date_field(node, key):
    date = parsedate_to_datetime(field(node, key))
    if date.tzinfo is None or date > datetime.now(timezone.utc):
        raise ValueError("Future or undated feed entry")
    return date.astimezone(NZ).isoformat()


def parse(xml, query=None, number=None):
    root = ET.fromstring(xml)
    channel, = root.findall("channel")
    if (root.tag != "rss" or field(channel, "title") != "DOC Sounds of Science Podcast"
            or field(channel, "link") != "https://www.doc.govt.nz/podcast"
            or any(tag.get("rel") in ("next", "prev", "previous") for tag in channel)):
        raise ValueError("Unexpected or paginated DOC podcast feed")
    built = date_field(channel, "lastBuildDate")
    copyright_text = field(channel, "copyright")
    episodes = []
    numbers = []
    for item in channel.findall("item"):
        title = field(item, "title")
        description = html.unescape(re.sub(r"<[^>]*>", " ", field(item, "description")))
        episode = None
        if item.find(PODCAST + "episode") is not None:
            episode = int(field(item, PODCAST + "episode"))
            numbers.append(episode)
        elif "trailer" not in title.casefold():
            raise ValueError("Unexpected unnumbered episode")
        length = field(item, ITUNES + "duration")
        if not re.fullmatch(r"[0-9]+:[0-5][0-9]:[0-5][0-9]", length):
            raise ValueError("Unexpected episode duration")
        media, = item.findall("enclosure")
        if media.get("type") != "audio/mpeg":
            raise ValueError("Unexpected audio type")
        transcripts = [dict(url=link(t.get("url", ""), {"transcripts.blubrry.com"}), type=t.get("type"))
                       for t in item.findall(PODCAST + "transcript")]
        record = dict(episode=episode, title=title, published=date_field(item, "pubDate"),
                      duration_hms=length,
                      audio_url=link(media.get("url", ""), {"media.blubrry.com"}), transcripts=transcripts)
        if query:
            record["matched_fields"] = [key for key, text in (("title", title), ("description", description))
                                        if normalise(query) in normalise(text)]
        episodes.append(record)
    if not numbers or sorted(numbers) != list(range(1, len(numbers) + 1)):
        raise ValueError("Missing or repeated episode numbers")
    if len({r["audio_url"] for r in episodes}) != len(episodes):
        raise ValueError("Repeated audio entry")
    episodes.sort(key=lambda r: datetime.fromisoformat(r["published"]), reverse=True)
    latest = episodes[0]["published"]
    if datetime.fromisoformat(built) < datetime.fromisoformat(latest) or date_field(channel, "pubDate") != latest:
        raise ValueError("Feed dates disagree with newest entry")
    rows = [r for r in episodes if (number is None or number == r["episode"])
            and (not query or r["matched_fields"])]
    if not rows:
        raise InputError("No matching episode in this feed. Check the episode number or search term.")
    meta = provenance(SOURCE, OWNER, latest_data=latest, licence=copyright_text)
    meta.update(feed_built=built, feed_total=len(episodes), returned=len(rows), paging_complete=True,
                time_zone="Pacific/Auckland", scope="Published RSS items only. Publication dates can be historical.")
    return result_envelope(rows, meta)


def lookup(args):
    parser = Parser(description=__doc__, allow_abbrev=False)
    filters = parser.add_mutually_exclusive_group()
    filters.add_argument("--query", help="phrase in a title or description, ignoring case and macrons")
    filters.add_argument("--episode", type=int, help="published episode number")
    parser.add_argument("--json", action="store_true")
    try:
        opts = parser.parse_args(args)
        if opts.query is not None and not normalise(opts.query):
            raise InputError("Supply a non-empty phrase")
        if opts.episode is not None and opts.episode <= 0:
            raise InputError("Episode must be positive")
        data, _, final = nzfetch.fetch_bytes(SOURCE, timeout=12, max_bytes=2_000_000,
                                              allowed_hosts={"feeds.blubrry.com"}, expect_json=False)
        if final != SOURCE:
            raise ValueError("Podcast feed moved")
        return parse(data.decode("utf-8"), opts.query, opts.episode)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(SOURCE, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(SOURCE, OWNER), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, ET.ParseError, OverflowError, TypeError) as exc:
        return error_envelope(6, f"Invalid podcast feed: {exc}", provenance(SOURCE, OWNER))


def main(args):
    data = lookup(args)
    meta = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | {SOURCE} | retrieved {meta['retrieved_at']}")
        print(f"{meta['licence']} | newest item {meta['latest_data']} | {meta['returned']} of {meta['feed_total']} items")
        for r in data["results"]:
            print(f"\n{r['title']} | {r['published']} | {r['duration_hms']} (h:mm:ss)")
            if "matched_fields" in r:
                print("Matched " + ", ".join(r["matched_fields"]))
            print(r["audio_url"])
            for t in r["transcripts"]:
                print(f"Transcript ({t['type']}): {t['url']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
