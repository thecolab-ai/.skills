#!/usr/bin/env python3
"""Find episodes in the History of Aotearoa New Zealand public RSS feed."""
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

SOURCE = "https://feeds.acast.com/public/shows/646b293a1848550012cb049c"
OWNER = "History of Aotearoa New Zealand"
ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"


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


def field(node, tag):
    items = node.findall(tag)
    if len(items) != 1 or not (items[0].text or "").strip():
        raise ValueError(f"Missing or duplicated {tag}")
    return items[0].text.strip()


def date_field(node, key):
    date = parsedate_to_datetime(field(node, key))
    if date.tzinfo is None or date > datetime.now(timezone.utc):
        raise ValueError("Future or undated feed entry")
    return date.astimezone(NZ).isoformat()


def duration(value):
    if not re.fullmatch(r"(?:\d+:)?[0-5]?\d:[0-5]\d", value):
        raise ValueError("Invalid duration")
    h, m, s = ([0] + list(map(int, value.split(":"))))[-3:]
    if not (h or m or s):
        raise ValueError("Zero duration")
    return f"{h}:{m:02}:{s:02}"


def check_numbers(numbers):
    groups = {}
    for value in numbers:
        major, _, minor = value.partition(".")
        groups.setdefault(int(major), []).append(int(minor or 0))
    if not groups or sorted(groups) != list(range(1, len(groups) + 1)):
        raise ValueError("Gap in numbered feed")
    for parts in groups.values():
        if parts != [0] and sorted(parts) != list(range(1, len(parts) + 1)):
            raise ValueError("Missing or repeated episode part")


def episode_record(item, episode, query):
    title = field(item, "title")
    description = html.unescape(re.sub(r"<[^>]*>", " ", field(item, "description")))
    flags = item.findall(ITUNES + "explicit")
    flag = (flags[0].text or "").strip().casefold() if len(flags) == 1 else ""
    explicit = {"true": True, "false": False}.get(flag)
    media, = item.findall("enclosure")
    url = media.get("url", "")
    parts = urlsplit(url)
    if (media.get("type") != "audio/mpeg" or parts.scheme != "https" or parts.netloc != "sphinx.acast.com"
            or parts.query or parts.fragment or not re.fullmatch(
                r"/p/open/s/646b293a1848550012cb049c/e/[\w.%-]+/media\.mp3", parts.path)):
        raise ValueError("Unexpected audio link")
    kind = field(item, ITUNES + "episodeType")
    if kind not in ("full", "bonus", "trailer"):
        raise ValueError("Unknown item type")
    record = dict(episode=episode, title=title, kind=kind, published=date_field(item, "pubDate"),
                  duration_hms=duration(field(item, ITUNES + "duration")), audio_url=url)
    if query:
        record["matched_fields"] = [key for key, text in (("title", title), ("description", description))
                                    if plain(query) in plain(text)]
    record["explicit"] = explicit
    return record


def matches_number(record, number, unnumbered):
    episode = record["episode"]
    if unnumbered:
        return episode is None
    if number == "0":
        return episode is None and plain(record["title"]).startswith("0 ")
    return number is None or episode == number or (episode or "").startswith(number + ".")


def parse(xml, query=None, number=None, unnumbered=False):
    root = ET.fromstring(xml)
    channel, = root.findall("channel")
    if (root.tag != "rss" or field(channel, "title") != OWNER
            or field(channel, "link") != "https://historyaotearoa.com"
            or any(tag.get("rel") in ("next", "prev", "previous") for tag in root.iter())):
        raise ValueError("Unexpected or paginated podcast feed")
    items = channel.findall("item")
    if not items:
        raise ValueError("Podcast feed contains no verifiable episode list")
    episodes, numbers, skipped = [], set(), []
    audio = set()
    for pos, item in enumerate(items, 1):
        try:
            episode = None
            if item.find(ITUNES + "episode") is not None:
                episode = field(item, ITUNES + "episode")
                if not re.fullmatch(r"[1-9]\d*(?:\.[1-9]\d*)?", episode) or episode in numbers:
                    raise ValueError("Invalid or repeated episode number")
            record = episode_record(item, episode, query)
            if record["audio_url"] in audio:
                raise ValueError("Repeated audio entry")
        except (ValueError, OverflowError, TypeError) as exc:
            label = (item.findtext("title") or "").strip() or "(untitled)"
            skipped.append(f"item {pos} {label}: {exc}")
            continue
        audio.add(record["audio_url"])
        if episode is not None:
            numbers.add(episode)
        episodes.append(record)
    if not skipped:
        check_numbers(numbers)
    episodes.sort(key=lambda r: datetime.fromisoformat(r["published"]), reverse=True)
    rows = [r for r in episodes if matches_number(r, number, unnumbered) and (not query or r["matched_fields"])]
    meta = provenance(SOURCE, OWNER, latest_data=episodes[0]["published"] if episodes else None,
                      licence=field(channel, "copyright"))
    meta.update(feed_total=len(items), returned=len(rows), paging_complete=True, time_zone="Pacific/Auckland",
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                warning="Historical feed only. Updates may be old. Audio availability and archive coverage unknown.")
    if skipped:
        meta["warning"] += (f" Partial feed. Latest date covers readable items only. Skipped {len(skipped)}: "
                            + "; ".join(skipped))
        if not rows:
            message = "No verified match. " if episodes else "No verifiable episodes. "
            return error_envelope(6, message + meta["warning"], meta)
    if episodes and not rows:
        raise InputError("No matching item in this feed. Check the episode label or topic.")
    return result_envelope(rows, meta)


def lookup(args):
    parser = Parser(description=__doc__, allow_abbrev=False)
    filters = parser.add_mutually_exclusive_group()
    filters.add_argument("--query", help="phrase in a title or description, ignoring case and macrons")
    filters.add_argument("--episode", help="number or part, e.g. 123 or 123.1, or 0 for the introduction")
    filters.add_argument("--unnumbered", action="store_true", help="items without a feed number, including updates")
    parser.add_argument("--json", action="store_true")
    try:
        opts = parser.parse_args(args)
        if opts.query is not None and not plain(opts.query):
            raise InputError("Supply a non-empty phrase")
        if opts.episode not in (None, "0") and not re.fullmatch(r"[1-9]\d*(?:\.[1-9]\d*)?", opts.episode):
            raise InputError("Use 0 for the introduction, a positive number or a part such as 123.1")
        data, _, final = nzfetch.fetch_bytes(SOURCE, timeout=12, max_bytes=2_000_000,
                                              allowed_hosts={"feeds.acast.com"}, expect_json=False)
        if final.split("#", 1)[0].removesuffix("/") != SOURCE:
            raise ValueError("Podcast feed moved")
        return parse(data.decode("utf-8"), opts.query, opts.episode, opts.unnumbered)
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
        print(f"{meta['licence']} | newest item {meta.get('latest_data', 'unknown')} | {meta['returned']} of {meta['feed_total']} items")
        print(meta["warning"])
        for r in data["results"]:
            print(r["episode"] or "unnumbered", r["kind"])
            print(f"\n{r['title']} | {r['published']} | {r['duration_hms']} (h:mm:ss)")
            if "matched_fields" in r:
                print("Matched " + ", ".join(r["matched_fields"]))
            if r["explicit"] is not None:
                print("Feed explicit flag", r["explicit"])
            print(r["audio_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
