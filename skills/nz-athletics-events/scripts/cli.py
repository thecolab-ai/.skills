#!/usr/bin/env python3
"""Find Athletics NZ events wholly within two inclusive calendar dates."""
import html
import argparse
from datetime import date, datetime, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch

HOST = "athletics.org.nz"
API = "https://athletics.org.nz/wp-json/tribe/events/v1/events"
OWNER = "Athletics New Zealand"
ZONE = "Pacific/Auckland"
SIZE = 25
NOTE = ("Only events wholly within this range. Pacific/Auckland calendar times, including overseas "
        "events. Not confirmed starts or entry status. Check event links for updates. "
        "Location notes come from the event description. Other locations or categories may be missing.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def label(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError
    return " ".join(unescape(value).split())


def optional_label(value):
    if not value or (isinstance(value, str) and not unescape(value).strip()):
        return None
    return label(value)


def timestamp(value):
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")


def location_note(description):
    """Keep explicit location lines without treating all prose as venue data."""
    if not isinstance(description, str) or not description.startswith("<p>"):
        return None
    paragraph, end, rest = description[3:].partition("</p>")
    if not end:
        return None
    update = paragraph.startswith("EVENT UPDATE:") and rest.lstrip().startswith("<p>")
    if update:
        paragraph, end, _ = rest.lstrip()[3:].partition("</p>")
        if not end:
            return None
    for part in re.split(r"<br\s*/?>", paragraph)[:2]:
        # Ignore links, hidden or deleted text and other unfamiliar markup.
        if re.search(r"<(?!/?(?:strong|em|b|sup)>)[^>]*>", part, re.I):
            return None
        line = " ".join(unescape(re.sub(r"<[^>]*>", "", part)).split())
        if re.fullmatch(r"[\w ’'–-]{2,60} \| \d[\d &–,-]*[A-Za-z]+(?: \d{4})?", line):
            return line
        place = r"([\w ’'–-]{1,80} in [\w ’'–-]{1,60})"
        held = re.search(r"will be held at " + place + r"\.?$", line)
        if update:
            held = re.search(r"event at " + place + r" on [A-Za-z]{3} \d{1,2} [A-Za-z]{3} \d{4}\.?$", line)
        if held:
            return held[1]
        city = re.search(r" [–—-] ([\w ’'-]+) \([A-Za-z]+ \d{1,2}(?:st|nd|rd|th)? [–—-] \d{1,2}(?:st|nd|rd|th)?\)$",
                         line.rstrip("\\"))
        if city:
            return city[1]
    return None


def with_ampersands(text):
    return re.sub(r"\band\b", "&", text)


def event(raw, start, end, zone):
    if (raw["status"] != "publish" or raw["hide_from_listings"] is not False
            or raw["timezone"] != ZONE or type(raw["all_day"]) is not bool
            or not re.fullmatch(r"https://athletics\.org\.nz/event/[^/?#\s]+/", raw["url"])):
        raise ValueError
    times = []
    for field in ("start_date", "end_date"):
        dt = timestamp(raw["utc_" + field]).replace(tzinfo=timezone.utc).astimezone(zone)
        if dt.replace(tzinfo=None) != timestamp(raw[field]):
            raise ValueError
        times.append(dt)
    first, last = times
    if first > last or not (start <= first.date() <= last.date() <= end):
        raise ValueError
    venue = raw.get("venue") or {}
    if not isinstance(venue, dict) or not isinstance(raw.get("categories", []), list):
        raise ValueError
    updated = timestamp(raw["modified_utc"]) if raw.get("modified_utc") else None
    if updated and updated > datetime.now(timezone.utc).replace(tzinfo=None):
        raise ValueError
    first, last = (t.date().isoformat() if raw["all_day"] else t.isoformat() for t in times)
    return dict(id=raw["id"], title=label(raw["title"]), url=raw["url"], start=first, end=last,
                all_day=raw["all_day"], timezone=ZONE,
                venue=label(venue["venue"]) if venue.get("venue") else None,
                city=label(venue["city"]) if venue.get("city") else None,
                address=optional_label(venue.get("address")),
                country=optional_label(venue.get("country")),
                location_note=location_note(raw.get("description")) if not venue.get("city") else None,
                categories=[label(c["name"]) for c in raw.get("categories", [])],
                modified_utc=updated.isoformat() + "Z" if updated else None)


def check_link(link, start, end, page, *, previous=False):
    if not isinstance(link, str):
        raise ValueError("Missing calendar link")
    target = urlsplit(link)
    params = parse_qs(target.query, keep_blank_values=True)
    # The previous link on page two omits the default page number.
    if previous:
        params.setdefault("page", ["1"])
    expected = dict(start_date=[str(start) + " 00:00:00"], end_date=[str(end) + " 23:59:59"],
                    per_page=[str(SIZE)], page=[str(page)], status=["publish"])
    if target._replace(query="").geturl().rstrip("/") != API or params != expected:
        raise ValueError("Calendar link changed page or filters")


def calendar(start, end):
    records, total, page = [], None, 1
    while True:
        params = dict(start_date=str(start), end_date=str(end), per_page=SIZE, page=page)
        url = API + "?" + urlencode(params)
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1500000,
                                            accept="application/json,*/*", expect_json=True)
        target = urlsplit(final)
        if (target._replace(query="").geturl().rstrip("/") != API
                or parse_qs(target.query, keep_blank_values=True) != parse_qs(urlsplit(url).query)):
            raise ValueError("Redirect changed the calendar request")
        data = json.loads(raw.decode("utf-8"))
        if isinstance(data, dict) and isinstance(data.get("data"), dict):
            status = data["data"].get("status")
            if status in (401, 403, 429):
                raise nzfetch.Blocked(f"WordPress denied access ({status})")
            if type(status) is int and 500 <= status < 600:
                raise nzfetch.FetchError(f"WordPress unavailable ({status})")
        if not isinstance(data, dict) or not isinstance(data["events"], list):
            raise ValueError
        if total is None:
            total = data["total"]
        if type(total) is not int or not 0 <= total <= 10 * SIZE:
            raise ValueError
        if not total and set(data) != {"events", "total", "total_pages", "rest_url"}:
            raise ValueError("Unrecognised empty calendar")
        pages = (total + SIZE - 1) // SIZE
        check_link(data["rest_url"], start, end, page)
        if page < pages:
            check_link(data["next_rest_url"], start, end, page + 1)
        if "previous_rest_url" in data:
            if page == 1:
                raise ValueError("Unexpected previous page")
            check_link(data["previous_rest_url"], start, end, page - 1, previous=True)
        if (type(data["total"]) is not int or total != data["total"]
                or type(data["total_pages"]) is not int or pages != data["total_pages"]
                or bool(data.get("next_rest_url")) != (page < pages)
                or len(data["events"]) != min(SIZE, total - len(records))):
            raise ValueError
        records.extend(data["events"])
        if page >= pages:
            return records, page
        page += 1


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--from", dest="start", type=date.fromisoformat, required=True, metavar="YYYY-MM-DD")
    parser.add_argument("--to", dest="end", type=date.fromisoformat, required=True, metavar="YYYY-MM-DD")
    parser.add_argument("--search", help="substring of title, venue, address, city, country, location note or category")
    parser.add_argument("--json", action="store_true")
    meta = provenance(API, OWNER, licence="Copyright © Athletics New Zealand")
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        alias = with_ampersands(term)
        if not 0 <= (args.end - args.start).days <= 365 or (args.search is not None and not term):
            raise Invalid("Use 1–366 consecutive days and a nonblank search")
        zone = NZ
        records, pages = calendar(args.start, args.end)
        rows, skipped, seen = [], [], set()
        for i, raw in enumerate(records, 1):
            ident = raw.get("id") if isinstance(raw, dict) else None
            try:
                if type(ident) is not int or ident <= 0 or ident in seen:
                    raise ValueError
                row = event(raw, args.start, args.end, zone)
            except (TypeError, ValueError, KeyError, OverflowError):
                skipped.append(f"row {i}" + (f" ID {ident}" if type(ident) is int else ""))
                continue
            seen.add(ident)
            fields = [row["title"], row["venue"], row["city"], row["address"], row["country"],
                      row["location_note"], *row["categories"]]
            if any(term in text or alias in with_ampersands(text) for text in map(plain, fields)):
                rows.append(row)
        meta.update(total=len(records), returned=len(rows), pages=pages, paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, note=NOTE,
                    start_date=str(args.start), end_date=str(args.end), search=args.search,
                    retrieved_at=provenance(API, OWNER)["retrieved_at"])
        if not records:
            meta["note"] = "No events listed for these dates. Check with organisers. " + NOTE
        elif not rows:
            if skipped:
                return error_envelope(6, "No verified match. Some events were unreadable.", meta)
            return error_envelope(2, "No matching events wholly within the range.", meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, "Calendar unavailable: " + str(exc), meta, retry_after=exc.retry_after)
    except (TypeError, ValueError, KeyError, AttributeError):
        return error_envelope(6, "Cannot verify calendar response, date range or pagination", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m.get("skipped", ""), m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "events across", m["pages"], "pages.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in doc["results"]:
            print(r["title"], "|", r["start"], "to", r["end"], "all day" if r["all_day"] else "")
            print("Venue:", r["venue"] or "unknown", "| City:", r["city"] or "unknown",
                  "| Categories:", ", ".join(r["categories"]) or "unlisted")
            if r["address"] or r["country"]:
                print("Address:", ", ".join(filter(None, (r["address"], r["country"]))))
            if r["location_note"]:
                print("Location from description:", r["location_note"])
            print(r["url"], "modified", r["modified_utc"] or "unknown")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
