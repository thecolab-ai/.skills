#!/usr/bin/env python3
"""Read upcoming NZ speedway race meeting listings."""
import argparse
import html
import json
import re
import sys
from urllib.parse import urlsplit
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

OWNER = "SpeedwayHub NZ"
SITE = "https://speedwayhub.nz"
INDEX = SITE + "/events"
NOTE = ("Unofficial upcoming index. Dates and times may be provisional or change. "
        "Check with the club for confirmation and rain-offs. Actual status and page "
        "update date unknown. Times as displayed, assumed Pacific/Auckland.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())

# HTML rel is a space-separated list of link types.
NEXT_REL = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=["'\s])|next(?=[\s>]))""", re.I)
PAGE_LINK = re.compile(
    r"""<(?:a|link)\b[^>]*\shref\s*=\s*["']?([^"'\s>?#]*?)"""
    r"""(?:\?(?:[^"'\s>#]*&(?:amp;)?)?page=|/page/)\d+\b""", re.I)


def paged(page, url):
    # Navigation may link to other paged sections of the same website.
    current = {"", url.rstrip("/"), urlsplit(url).path.rstrip("/")}
    return NEXT_REL.search(page) or any(path.rstrip("/") in current for path in PAGE_LINK.findall(page))


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def parse_card(card):
    if "\ufffd" in html.unescape(card) or card.count('href="/events/') != 1:
        raise ValueError("Unreadable or ambiguous meeting")
    path, = re.findall(r'href="(/events/[a-z0-9-]+-\d{4}-\d{2}-\d{2})"', card)
    day = datetime.strptime(path[-10:], "%Y-%m-%d").date()
    prefix = clean(card.split('<a href="/events/')[0])
    date_time = re.fullmatch(r"([A-Z]+) (\d{1,2}) (\w+)(?: • (\d{1,2}:\d{2} [AP]M))?", prefix)
    if not date_time:
        raise ValueError("Changed date, time or event flag")
    month, number, weekday, clock = date_time.groups()
    if ("SEP" if month == "SEPT" else month) != day.strftime("%b").upper() or (
            int(number) != day.day or weekday != day.strftime("%A")):
        raise ValueError("Event URL conflicts with the printed date")
    if clock:
        datetime.strptime(clock, "%I:%M %p")
    (tooltip, name), = re.findall(r'<h3 [^>]*title="([^"]+)">([^<]+)</h3>', card)
    (track_path, track, town), = re.findall(
        r'href="(/tracks/[a-z0-9-]+)"[^>]*>([^<]+)<!-- -->, <!-- -->([^<]+)</a>', card)
    title, track, town = map(clean, (name, track, town))
    if not title or not town or not track or title != clean(tooltip):
        raise ValueError("Inconsistent title or missing track")
    classes = [clean(tag) for tag in re.findall(r'<a href="/classes"[^>]*>(.*?)</a>', card, re.S)]
    extra = re.findall(r'<span\b[^>]*>\s*\+\s*(?:<!-- -->)?\s*(\d+)\s*</span>', card)
    if (len(classes) != card.count('href="/classes"') or not all(classes)
            or len(extra) > 1 or (extra and not classes)):
        raise ValueError("Changed class preview")
    return dict(date=day.isoformat(), listed_time=clock, title=title, track=track, town=town,
                class_preview=classes, additional_class_count=int(extra[0]) if extra else None,
                event_url=SITE + path, track_url=SITE + track_path)


def parse(page, today):
    if "</html>" not in page or paged(page, INDEX):
        raise ValueError("Incomplete or paged meeting list")
    text = clean(page)
    upcoming, = re.findall(r"Upcoming \( (\d+) \)", text)
    showing, = re.findall(r"Showing (\d+) events", text)
    cards = re.findall(r"<article\b[^>]*>(.*?)</article>", page, re.S)
    if not cards:
        raise ValueError("No verifiable upcoming meeting cards")
    if (showing != upcoming or int(showing) != len(cards)
            or len(cards) != page.count('<article') or len(cards) != page.count('</article>')
            or page.count('href="/events/') != sum(card.count('href="/events/') for card in cards)):
        raise ValueError("Incomplete list or conflicting upcoming counts")
    rows, skipped, seen = [], [], set()
    for i, card in enumerate(cards, 1):
        try:
            row = parse_card(card)
            if row["event_url"] in seen:
                raise ValueError("Repeated event URL")
            seen.add(row["event_url"])
            rows.append(row)
        except ValueError:
            heading = re.search(r'<h3\b[^>]*>(.*?)</h3>', card, re.S)
            path = re.search(r'href="(/events/[^"]+)"', card)
            label = clean(heading[1]) if heading else ""
            if not label or "\ufffd" in label:
                label = path[1] if path else "unknown meeting"
            skipped.append(f"#{i} {label}")
    if not rows:
        raise ValueError("No readable meeting cards")
    stale = sum(r["date"] < today for r in rows)
    if stale == len(rows):
        raise ValueError("Stale calendar. All upcoming listings have passed.")
    return sorted(rows, key=lambda r: r["date"]), stale, skipped


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--on", help="One date YYYY-MM-DD in New Zealand")
    parser.add_argument("--place", help="Part of a track name or town")
    parser.add_argument("--title", help="Part of a meeting title")
    parser.add_argument("--class", dest="race_class", help="Exact class label shown in the index preview")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        if args.on is not None:
            try:
                if datetime.strptime(args.on, "%Y-%m-%d").date().isoformat() != args.on:
                    raise ValueError
            except ValueError:
                raise Invalid("Use YYYY-MM-DD for the listed NZ date")
        if any(s is not None and not plain(s) for s in (args.place, args.title, args.race_class)):
            raise Invalid("Supply nonblank filters")
        race_class = plain(args.race_class)
        place, title = plain(args.place or ""), plain(args.title or "")
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=["speedwayhub.nz"], timeout=15, max_bytes=2500000)
        if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
            raise ValueError("Redirect changed the requested source")
        page = raw.decode("utf-8", "replace")
        today = datetime.now(NZ).date().isoformat()
        listed, stale, skipped = parse(page, today)
        if race_class and not skipped and not any(r["class_preview"] for r in listed if r["date"] >= today):
            raise ValueError("No verifiable class previews")
        rows = [r for r in listed if r["date"] >= today and (not args.on or args.on == r["date"])
                and (place in plain(r["town"]) or place in plain(r["track"])) and title in plain(r["title"])
                and (not race_class or any(race_class == plain(c) for c in r["class_preview"]))]
        warning = NOTE + " Class previews may be missing or incomplete."
        if stale:
            warning = f"Stale index. Excluded {stale} past entries. " + warning
        meta = provenance(url, OWNER, latest_data=listed[-1]["date"])
        meta.update(listed=len(listed) + len(skipped), excluded_past=stale, as_of=today, returned=len(rows),
                    skipped_count=len(skipped), skipped=skipped, paging_complete=True,
                    partial=bool(skipped), warning=warning, time_zone="Pacific/Auckland")
        if not rows and skipped:
            result = error_envelope(6, "No verified match in partial calendar", meta)
        elif not rows:
            message = ("No matching preview label. Class previews may be incomplete." if race_class else
                       "No matching upcoming listings. Check spelling and date. Race status unknown.")
            raise Invalid(message)
        else:
            result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify speedway calendar: {exc}"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {url} | retrieved {meta['retrieved_at']} | {len(rows)}/{meta['listed']} | Pacific/Auckland")
        print(warning)
        if skipped:
            print("Partial. Skipped", len(skipped), *skipped)
        for r in rows:
            print(r["date"], r["listed_time"] or "Time unknown", r["title"], r["track"], r["town"], sep=" | ")
            if r["class_preview"]:
                extra = r["additional_class_count"]
                print("Class preview", ", ".join(r["class_preview"]), f"+{extra}" if extra else "")
            print(r["event_url"], r["track_url"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
