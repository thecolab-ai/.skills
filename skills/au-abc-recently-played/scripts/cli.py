#!/usr/bin/env python3
"""Read the latest page of ABC radio music plays for one station."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Australian Broadcasting Corporation"
TERMS = "© ABC. Personal, non-commercial use only."
API = "https://music.abcradio.net.au/api/v1/plays/search.json"
STATIONS = ("triplej", "doublej", "unearthed")
LIMIT = 25
ZONE = "Australia/Sydney"
NOTE = "First page of logged plays only. Regional broadcasts may differ. Current track unknown."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def station_code(name):
    code = plain(name).replace(" ", "")
    return "unearthed" if code == "triplejunearthed" else code


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_json(url, **options):
    options.update(accept="application/json,*/*", expect_json=True)
    body, _, final = nzfetch.fetch_bytes(url, **options)
    # Compare decoded pairs including repeats, allowing reordered or re-encoded parameters.
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(expected.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Redirect changed the source or request parameters")
    return json.loads(body.decode("utf-8"))


def label(raw):
    if not isinstance(raw, str) or not raw.strip() or "\ufffd" in raw or not raw.isprintable():
        raise ValueError("Missing or unreadable label")
    return raw.strip()


def optional_label(value):
    try:
        return label(value)
    except ValueError:
        return None


def details(item):
    recording = item.get("recording")
    recording = recording if isinstance(recording, dict) else {}
    release = item.get("release")
    source = "play"
    # Unearthed displays the first recording release when the play has no release.
    if release is None:
        releases = recording.get("releases")
        if isinstance(releases, list) and releases:
            source = "recording"
            release = releases[0]
    release = release if isinstance(release, dict) else {}
    artists = recording.get("artists")
    australian = []
    if isinstance(artists, list):
        for artist in artists:
            if isinstance(artist, dict) and artist.get("is_australian") is True:
                name = optional_label(artist.get("name"))
                if name:
                    australian.append(name)
    title = optional_label(release.get("title"))
    return dict(release_title=title, release_source=source if title else None,
                release_year=optional_label(release.get("release_year")), australian_artists=australian)


def play(item, station, zone, now):
    if item["entity"] != "Play" or item["service_id"] != station:
        raise ValueError("Unexpected station or record type")
    raw = item["played_time"]
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|\+00:00)", raw):
        raise ValueError("Invalid UTC play time")
    stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if stamp > now:
        raise ValueError("Future play time")
    summary = item["summary"]
    return dict(play_id=label(item["arid"]), title=label(summary["title"]), artist=label(summary["artist"]),
                played_utc=stamp.isoformat().replace("+00:00", "Z"), played_sydney=stamp.astimezone(zone).isoformat(),
                **details(item))


def parse(feed, station, now, meta):
    if (not isinstance(feed, dict) or type(feed.get("total")) is not int or feed["total"] < 0
            or type(feed.get("offset")) is not int or feed["offset"] != 0
            or type(feed.get("limit")) is not int or feed["limit"] != LIMIT
            or "error" in feed
            or (feed["total"] <= LIMIT and any(k in feed for k in ("next", "nextPage")))
            or not isinstance(feed.get("items"), list) or len(feed["items"]) != min(feed["total"], LIMIT)):
        raise ValueError("Incomplete or unexpected ABC play page")
    zone = ZoneInfo(ZONE)
    items = feed["items"]
    ids = Counter(r["arid"].strip() for r in items
                  if isinstance(r, dict) and isinstance(r.get("arid"), str))
    rows, skipped = [], []
    for pos, item in enumerate(items, 1):
        try:
            row = play(item, station, zone, now)
            if ids[row["play_id"]] != 1:
                raise ValueError("Duplicate or invalid play ID")
        except (KeyError, ValueError, TypeError, OverflowError) as exc:
            skipped.append(f"Play {pos}: {exc}")
            continue
        rows.append(row)
    meta.update(station=station, total=feed["total"], page_count=len(items), returned=len(rows),
                paging_complete=len(items) == feed["total"], partial=bool(skipped) or len(rows) < feed["total"],
                skipped=skipped, skipped_count=len(skipped), timezone=ZONE, note=NOTE)
    if not items:
        if set(feed) != {"total", "offset", "limit", "items"}:
            raise ValueError("Unverified empty ABC play page")
        meta["note"] = "None listed. Recent plays unknown. " + NOTE
        return result_envelope([], meta)
    if not rows:
        raise ValueError("No verifiable plays")
    times = [r["played_utc"] for r in rows]
    if times != sorted(times, reverse=True):
        raise ValueError("Unexpected ABC play order")
    meta["latest_data"] = times[0]
    latest = datetime.fromisoformat(times[0].replace("Z", "+00:00"))
    if now - latest > timedelta(hours=2):
        meta["note"] = "Latest verified ABC play is over two hours old. Recent plays unknown. " + NOTE
    return result_envelope(rows, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("station", type=station_code, choices=STATIONS)
    parser.add_argument("--search", help="artist or title substring in these 25 plays")
    parser.add_argument("--json", action="store_true")
    url = API
    meta = provenance(url, OWNER, licence=TERMS)
    try:
        args = parser.parse_args(argv)
        query = plain(args.search)
        if args.search is not None and not query:
            raise Invalid("Enter an artist or title")
        url = f"{API}?station={args.station}&limit={LIMIT}"
        feed = fetch_json(url, allowed_hosts={"music.abcradio.net.au"}, timeout=12, max_bytes=2_000_000)
        now = datetime.now(timezone.utc)
        meta = provenance(url, OWNER, licence=TERMS, retrieved_at=now.isoformat())
        doc = parse(feed, args.station, now, meta)
        if query and doc["results"]:
            matches = [r for r in doc["results"] if query in plain(r["artist"]) or query in plain(r["title"])]
            if not matches:
                meta["returned"] = 0
                if meta["skipped"]:
                    raise ValueError("No verified match on an incomplete ABC page")
                raise Invalid("No matching artist or title on this page. Earlier plays unknown.")
            meta.update(search=args.search, returned=len(matches))
            doc["results"] = matches
        return doc
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, f"Missing time zone data for {ZONE}", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Network error: {exc}", provenance(url, OWNER, licence=TERMS),
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        meta["returned"] = 0
        return error_envelope(6, str(exc), meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], *m.get("skipped", []), file=sys.stderr)
        if m.get("note"):
            print(m["note"], file=sys.stderr)
    else:
        print(OWNER, m["station"], m["source_url"], "retrieved", m["retrieved_at"])
        print(TERMS, m["note"])
        print(m["returned"], "of", m["page_count"], "on page,", m["total"], "reported by feed.",
              "Skipped", m["skipped_count"], *m["skipped"])
        print(ZONE, "| Artist | Title | Release | ABC Australian artist flags")
        for r in doc["results"]:
            release = r["release_title"] or "unknown"
            if r["release_year"]:
                release += " (" + r["release_year"] + ")"
            if r["release_source"] == "recording":
                release += " [first recording release]"
            print(r["played_sydney"], r["artist"], r["title"], release,
                  ", ".join(r["australian_artists"]) or "none supplied", sep=" | ")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
