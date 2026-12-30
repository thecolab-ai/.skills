#!/usr/bin/env python3
"""Find NZ Fringe Festival listings or read a show's performance times in Wellington."""
from collections import Counter
import unicodedata
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

# A rel attribute can contain several space-separated link types.
NEXT_PAGE = re.compile(r"""\srel\s*=\s*(?:["'][^"'<>]*\s|["']?)next(?=[\s"'/>])""", re.I)
OWNER = "New Zealand Fringe Festival"
BASE = "https://tickets.fringe.co.nz/"
LIST = BASE + "events/"
IDENT = r"[0-9]+:[0-9]+"
WARNING = "Programme listings only. Unlisted changes, prices and ticket availability unknown."


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=["tickets.fringe.co.nz"], timeout=18, max_bytes=4_000_000)
    final = re.sub("%3[aA]", ":", final)
    page = body.decode("utf-8", "replace")
    target = final.split("#", 1)[0].removesuffix("/")
    if target != url.removesuffix("/"):
        # A one-session event opens directly at /event/<event>/<performance>/.
        match = re.fullmatch(re.escape(url) + rf"/({IDENT})", target)
        if not match or not re.fullmatch(re.escape(BASE) + "event/" + IDENT, url):
            raise ValueError("Redirect changed the requested page")
        if "data-performances=" not in page:
            raise ValueError("Redirect without performance data")
        data = calendar_data(page)
        if (data["eventId"] != url.rsplit("/", 1)[1] or not isinstance(data["times"], dict)
                or len(data["times"]) != 1):
            raise ValueError("Redirect changed the event")
        sessions, = data["times"].values()
        if not isinstance(sessions, list) or len(sessions) != 1 or sessions[0]["id"] != match[1]:
            raise ValueError("Redirect changed the performance")
    return page


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(text):
    return plain(text)


def one(pattern, page):
    value, = re.findall(pattern, page, re.S)
    return " ".join(html.unescape(re.sub("<[^>]+>", "", value)).split())


def fetch(url):
    page = fetch_text(url)
    if ("</html>" not in page or "\ufffd" in page or
            NEXT_PAGE.search(page)
            or re.search(r"""class="page-numbers|>Load more<""", page, re.I)):
        raise ValueError("Unexpected or paginated programme")
    return page


def listings(page, skipped):
    cards = page.split('class="card text-left"')[1:]
    if (not cards or len(cards) != page.count("<!--Card End-->")
            or page.count('href="/event/') > len(cards)):
        raise ValueError("Empty or incomplete programme")
    copies = {}
    for position, block in enumerate(cards, 1):
        card = block.split("<!--Card End-->")[0]
        try:
            key = one(fr'href="/event/({IDENT})"', card)
        except ValueError:
            skipped.append(f"card {position}")
            continue
        try:
            genre = one(r"<small>(.*?)</small>", card)
            title = one(r'<h4 class="primary-color two-line-clamp">(.*?)</h4>', card)
            venue = one(r'<span class="one-line-clamp">(.*?)</span>', card)
            if not title or not venue:
                raise ValueError("Missing show details")
            row = dict(id=key, title=title, venue=venue, genre=genre or None, url=BASE + "event/" + key)
        except ValueError:
            row = None
        copies.setdefault(key, []).append(row)
    shows = []
    for key, pair in copies.items():
        if len(pair) == 2 and pair[0] and pair[0] == pair[1]:
            shows.append(pair[0])
        else:
            skipped.append(key)
    if not shows:
        raise ValueError("No matching programme copies")
    return shows


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def calendar_data(page):
    raw_matches = re.findall(r"data-performances='([^']+)'", page)
    if not raw_matches:
        if ('<title>Fringe Festival</title>' in page and "data-performances" not in page
                and re.search(r'<div id="error-message" class="alert alert-danger" role="alert">\s*'
                              r'Event currently unavailable\.\s*</div>', page)):
            raise Invalid("Event not found or currently unavailable.")
        raise ValueError("Unrecognised performance calendar")
    raw, = raw_matches
    return json.loads(html.unescape(raw), object_pairs_hook=unique_fields)


def event_details(page):
    fields = {"calendar": "date_label", "icon_duration": "duration", "subvenue": "room",
              "age-restriction": "age_restriction", "warning": "content_warning"}
    details = {}
    for item in re.findall(r"<li\b[^>]*>(.*?)</li>", page, re.S):
        icon = re.search(r'/images/([a-z_-]+)\.svg"', item)
        if icon and icon[1] in fields:
            value = " ".join(html.unescape(re.sub("<[^>]+>", " ", item)).split())
            details[fields[icon[1]]] = value or None
    return details


def performance(item, day, date_set):
    ident = item["id"]
    if not re.fullmatch(IDENT, ident):
        raise ValueError("Bad performance ID")
    fmt = item.get("presentationFormat")
    if fmt is not None and not isinstance(fmt, str):
        raise ValueError("Invalid presentation format")
    if day == "" and None in date_set and fmt == "DIGITAL_OD" and all(
            item.get(k) is None for k in ("performanceTime", "performanceDate", "performanceRealTime")):
        return None, dict(performance_id=ident, start_local=None, format=fmt)
    start = datetime.strptime(item["performanceRealTime"], "%Y-%m-%d %H:%M:%S")
    label = datetime.strptime(item["performanceTime"], "%I:%M %p").time()
    if start.strftime("%d/%m/%Y") != day or label != start.time():
        raise ValueError("Inconsistent performance date or time")
    listed_day = day
    if day not in date_set and start.hour < 6:
        listed_day = (start.date() - timedelta(days=1)).strftime("%d/%m/%Y")
    if listed_day not in date_set:
        raise ValueError("Unlisted performance date")
    return listed_day, dict(performance_id=ident, start_local=start.isoformat(), format=fmt)


def calendar(page, key, skipped):
    data = calendar_data(page)
    dates, times = data["dates"], data["times"]
    title = one(r'<meta property="og:title" content="([^"]+)"', page)
    venue = one(r'/images/location\.svg"[^>]*></span>\s*([^<]+)</li>', page)
    if (not title or not venue or data["eventId"] != key or not isinstance(dates, list)
            or not isinstance(times, dict)):
        raise ValueError("Unrecognised performance calendar")
    date_set = set(dates)
    matched_dates = set()
    rows = []
    ids = Counter(item["id"] for items in times.values() if isinstance(items, list)
                  for item in items if isinstance(item, dict) and isinstance(item.get("id"), str))
    for day, items in times.items():
        if not isinstance(items, list) or not items:
            raise ValueError("Incomplete performance date")
        for position, item in enumerate(items, 1):
            ident = item.get("id") if isinstance(item, dict) else None
            try:
                listed_day, row = performance(item, day, date_set)
                if ids[ident] != 1:
                    raise ValueError("Duplicate performance")
            except (KeyError, ValueError, TypeError, OverflowError):
                skipped.append(f"{day or 'on demand'} session {position} ({ident or 'unknown ID'})")
                # A damaged session can account for its own listed date only.
                if (day or None) in date_set:
                    matched_dates.add(day or None)
                continue
            matched_dates.add(listed_day)
            rows.append(row)
    if not rows or matched_dates != date_set:
        raise ValueError("Unrecognised performance calendar")
    return title, venue, sorted(rows, key=lambda row: (row["start_local"] is None, row["start_local"] or "", row["performance_id"]))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--search", help="substring of show title, venue or genre")
    mode.add_argument("--event", help="event ID from the listing, e.g. 446:10459")
    parser.add_argument("--json", action="store_true")
    url = LIST
    try:
        args = parser.parse_args(argv)
        note = WARNING
        skipped = []
        if args.search is not None:
            term = fold(args.search.strip())
            if not term:
                raise Invalid("Enter a non-empty search")
            shows = listings(fetch(url), skipped)
            rows = [r for r in shows if any(term in fold(r[k] or "") for k in ("title", "venue", "genre"))]
            if not rows and skipped:
                raise ValueError("Incomplete listing")
            if not rows:
                raise Invalid("No matching listing. Programme coverage unknown.")
            meta = provenance(url, OWNER)
            meta.update(listed=len(shows))
            titles = {r["id"]: r["title"] for r in rows}
            note += " Cards are undated. Check the event ID for dates."
        else:
            if not re.fullmatch(IDENT, args.event):
                raise Invalid("Use the numeric event ID including its colon")
            url = BASE + "event/" + args.event
            page = fetch(url)
            title, venue, rows = calendar(page, args.event, skipped)
            dated = [r["start_local"][:10] for r in rows if r["start_local"]]
            latest = max(dated) if dated else None
            if not skipped and latest and latest < datetime.now(NZ).date().isoformat():
                note = "Historical dates only. " + note
            meta = provenance(url, OWNER, latest_data=latest)
            meta.update(event_details(page))
            meta.update(title=title, venue=venue, event_id=args.event, listed=len(rows), latest_data=latest)
            titles = {args.event: title}
        cancelled = [key for key, name in titles.items()
                     if re.search(r"(?:\s|[-–—])\s*(?:CANCELLED|\(CANCELLED\))$", name, re.I)]
        if cancelled:
            meta["cancelled_in_title"] = cancelled
            note = "Festival title marked CANCELLED for " + ", ".join(cancelled) + ". " + note
        if skipped:
            note += f" Skipped {len(skipped)} inconsistent entries. " + ", ".join(skipped)
        meta.update(skipped_count=len(skipped), skipped=skipped)
        meta.update(matches=len(rows), partial=True, warning=note, time_zone="Pacific/Auckland",
                    updated_at=None, paging_complete=True)
        result = result_envelope(rows, meta)
    except (ValueError, KeyError, TypeError, AttributeError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            if url != LIST and exc.status == 404 and not exc.limited:
                code = 2
            else:
                code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else "Missing or inconsistent festival programme data"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{url} | retrieved {meta['retrieved_at']} | {len(rows)} of {meta['listed']} listed | {note}")
        if args.event:
            print(title, venue, "Wellington local time", sep=" | ")
            for field in ("date_label", "room", "duration", "age_restriction", "content_warning"):
                if meta.get(field):
                    print(field.replace("_", " "), meta[field], sep=" | ")
            for r in rows:
                print(r["start_local"] or "on-demand (undated)", r["format"] or "format unknown")
        else:
            for r in rows:
                print(r["id"], r["title"], r["venue"], r["genre"] or "genre unknown", r["url"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
