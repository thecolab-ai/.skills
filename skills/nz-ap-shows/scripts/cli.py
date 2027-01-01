#!/usr/bin/env python3
"""Look up New Zealand Royal Agricultural Society events by month."""
import argparse
import calendar
import unicodedata
import html
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SITE = "https://www.ras.org.nz"
API = SITE + "/wp-json/tribe/events/v1/events"
OWNER = "Royal Agricultural Society of New Zealand"
NOTE = ("Published calendar dates only. Includes recurring and possibly stale entries. "
        "Edition, cancellations, venue changes and gate times unconfirmed.")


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
    return re.sub(r"\s*&\s*", "&", plain(text))


def label(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value or "<" in value:
        raise ValueError("Missing or unexpected listing text")
    text = " ".join(html.unescape(value).split())
    if not text:
        raise ValueError("Empty listing text")
    return text


def stamp(value):
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")


def utc_warning(raw, start, end):
    zone = raw["timezone"]
    for key, local in (("utc_start_date", start), ("utc_end_date", end)):
        if key not in raw:
            continue
        try:
            utc = stamp(raw[key])
        except (ValueError, TypeError):
            return "Cannot verify the UTC timestamps. Check the listing page."
        if utc == local:
            return "Local and UTC values are identical. API dates may differ from the listing page."
        offset = local.replace(tzinfo=NZ).utcoffset() if zone == "Pacific/Auckland" else timedelta(hours=int(zone[4:]))
        if local - utc != offset:
            return f"Local and UTC timestamps disagree with {zone}. Check dates on the listing page."
    return None


def event(raw, first, last, today):
    link = raw["url"]
    if (raw["status"] != "publish" or raw["hide_from_listings"] is not False
            or not re.fullmatch(re.escape(SITE) + r"/event/[a-zA-Z0-9-]+/(?:\d{4}-\d{2}-\d{2}/)?", link)
            or raw["timezone"] not in ("Pacific/Auckland", "UTC+12", "UTC+13")):
        raise ValueError("Unexpected event, zone or link")
    start, end = stamp(raw["start_date"]), stamp(raw["end_date"])
    modified = stamp(raw["modified_utc"])
    if (start > end or start.date() > last or end.date() < first or modified.date() > today
            or (re.search(r"/\d{4}-\d{2}-\d{2}/$", link) and not link.endswith(f"/{start.date()}/"))):
        raise ValueError("Conflicting event or revision dates")
    venue = {} if raw["venue"] == [] else raw["venue"]
    if not isinstance(venue, dict):
        raise ValueError("Unexpected venue")
    warnings = []
    if venue and venue.get("status") != "publish":
        venue = {}
        warnings.append("Venue unknown. No public venue record.")
    location = {key: label(venue[key]) if venue.get(key) else None for key in ("venue", "address", "city")}
    postcode = venue.get("zip")
    location["postcode"] = postcode if isinstance(postcode, str) and re.fullmatch(r"[0-9]{4}", postcode) else None
    description = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "",
                         raw["description"], flags=re.I | re.S)
    # A blank label cannot identify a number from the next paragraph.
    description = html.unescape(re.sub(r"<[^>]*>", "|", description))
    numbers = set(re.findall(r"\bNAIT National No:\s*([0-9]{6})\b", description, re.I))
    nait = numbers.pop() if len(numbers) == 1 else None
    if not isinstance(raw["categories"], list):
        raise ValueError("Invalid categories")
    title = label(raw["title"])
    if any(int(year) != start.year for year in re.findall(r"(?<!\d)20\d\d(?!\d)", link + " " + title)):
        warnings.append("Title or URL also cites another year. Verify this edition.")
    if re.search(r"\bno show\b", plain(title)):
        warnings.append("Title says NO SHOW. Calendar dates are not evidence of a scheduled show.")
    if re.search(r"cancel|postpon|reschedul", title + " " + raw["description"], re.I):
        warnings.append("Possible cancellation or date change mentioned. Check the listing.")
    conflict = utc_warning(raw, start, end)
    if conflict:
        warnings.append(conflict)
    if (today - modified.date()).days > 180:
        warnings.append("Record last modified over 180 days ago.")
    if end.date() < today:
        warnings.append("Listed dates have passed.")
    return dict(title=title, nait_number=nait, start_date=start.date().isoformat(), end_date=end.date().isoformat(),
                categories=[label(c["name"]) for c in raw["categories"]] or None, **location,
                modified_utc=modified.isoformat() + "Z", source_zone=raw["timezone"], warnings=warnings, url=link)


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=["www.ras.org.nz"], timeout=14,
                                        max_bytes=1500000, accept="application/json,*/*", expect_json=True)
    target = urlsplit(final)
    if (target._replace(query="", fragment="").geturl() not in (API, API + "/")
            or sorted(parse_qsl(target.query, keep_blank_values=True)) != sorted(parse_qsl(urlsplit(url).query))):
        raise ValueError("Calendar redirect changed the month or paging")
    reply = json.loads(raw.decode("utf-8"))
    if isinstance(reply, dict) and isinstance(reply.get("data"), dict):
        status = reply["data"].get("status")
        if status in (401, 403, 429):
            raise nzfetch.Blocked(f"WordPress denied access ({status})")
        if type(status) is int and 500 <= status < 600:
            raise nzfetch.FetchError(f"WordPress unavailable ({status})")
    return reply


def parse(data, first, last, today):
    if (not isinstance(data["events"], list) or type(data["total"]) is not int
            or data["total"] != len(data["events"]) or not 0 <= data["total"] <= 50
            or type(data["total_pages"]) is not int or data["total_pages"] != int(bool(data["total"]))
            or data.get("next_rest_url")):
        raise ValueError("Incomplete or paged calendar. Events unknown.")
    if not data["events"] and set(data) != {"events", "total", "total_pages", "rest_url"}:
        raise ValueError("Unrecognised empty calendar response")
    rest = data["rest_url"]
    expected = (f"{API}/?page=1&per_page=50&start_date={first} 00:00:00"
                f"&end_date={last} 23:59:59&status=publish")
    if rest != expected:
        raise ValueError("Requested month not confirmed")
    rows, skipped = [], []
    for index, raw in enumerate(data["events"], 1):
        try:
            rows.append(event(raw, first, last, today))
        except (ValueError, KeyError, TypeError):
            name = f"entry {index}"
            if isinstance(raw, dict) and raw.get("status") == "publish" and raw.get("hide_from_listings") is False:
                try:
                    name = label(raw.get("title"))
                except ValueError:
                    pass
            skipped.append(name)
    if skipped and not rows:
        raise ValueError(f"No verifiable events. Skipped {len(skipped)}: " + ", ".join(skipped))
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Repeated event URL")
    return rows, skipped


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("month", help="YYYY-MM")
    parser.add_argument("--search", help="Part of a title, venue, address, town, postcode, NAIT number or category")
    parser.add_argument("--json", action="store_true")
    url = API
    try:
        args = parser.parse_args(argv)
        term = fold(args.search or "")
        if args.search is not None and not term:
            raise Invalid("Enter nonblank search text")
        try:
            first = date.fromisoformat(args.month + "-01")
            if first.isoformat()[:7] != args.month:
                raise ValueError
        except ValueError:
            raise Invalid("Use YYYY-MM") from None
        last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
        url += f"?per_page=50&start_date={first}&end_date={last}&page=1"
        data = fetch(url)
        listed, skipped = parse(data, first, last, datetime.now(NZ).date())
        rows = [r for r in listed if any(term in fold(v or "") for v in
                (r["title"], r["city"], r["venue"], r["address"], r["postcode"], r["nait_number"],
                 *(r["categories"] or [])))]
        note = NOTE
        if skipped:
            note += f" Skipped {len(skipped)}: " + ", ".join(skipped) + "."
            if not rows:
                raise ValueError("Matches unknown. " + note)
        if listed and not rows:
            raise Invalid("No matching calendar entries for this month")
        meta = provenance(url, OWNER, latest_data=max((r["modified_utc"] for r in rows), default=None))
        meta.update(calendar=SITE + "/events/", month=args.month, listed=data["total"], returned=len(rows),
                    skipped=len(skipped), skipped_names=skipped,
                    paging_complete=True, partial=True, warning=note, time_zone="NZ dates as published")
        if not listed:
            meta["warning"] += " No shows listed for this month. Other events unknown."
        result = result_envelope(rows, meta)
    except (ValueError, TypeError, KeyError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify RAS events: {exc}"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {url} | retrieved {meta['retrieved_at']} | {len(rows)}/{meta['listed']} | NZ dates")
        print(meta["warning"])
        for r in rows:
            print(r["start_date"], r["end_date"], r["title"], ", ".join(r["categories"] or ["category unknown"]), sep=" | ")
            print(r["venue"] or "venue unknown", r["address"] or "address unknown", r["city"] or "city unknown", sep=" | ")
            if r["postcode"]:
                print("Postcode", r["postcode"])
            if r["nait_number"]:
                print("NAIT National No.", r["nait_number"])
            print(r["url"], "modified", r["modified_utc"], *r["warnings"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
