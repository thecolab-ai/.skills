#!/usr/bin/env python3
"""Find NSW Return and Earn points by printed postcode or text in the site name or address."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://returnandearn.org.au/map"
OWNER = "NSW Return and Earn"
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
NOTE = ("Regular hours in site local time. No update date, live availability or holiday coverage guaranteed. "
        "Check closure flags and notices before using any timetable. Missing features are unknown.")
PAGE_SIZE = 10
NEXT_LINK = r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=["'\s])|next(?=[\s/>]))"""


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def points(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    # The map streams one JSON array across many ordered script elements.
    if not page.rstrip().endswith("</html>") or re.search(NEXT_LINK, page, re.I):
        raise ValueError("Incomplete or paged map")
    blocks = re.findall(r'<script[^>]*>self\.__next_f\.push\((.*?)\)</script>', page, re.S)
    frames = [json.loads(b) for b in blocks]
    stream = "".join(f[1] for f in frames if f[0] == 1)
    _, body = stream.split('"returnPoints":')
    entries, end = json.JSONDecoder().raw_decode(body)
    if not isinstance(entries, list) or not entries or not body.startswith(',"returnPointTypes":', end):
        raise ValueError("Missing or incomplete point list")
    return entries


def text(value):
    if not isinstance(value, str) or not value.strip() or value.startswith("$") or "\ufffd" in value:
        raise ValueError("Missing or unresolved text")
    return value.strip()


def notices(item):
    result = []
    for field in ("additionalContent", "content"):
        blocks = item[field]
        if blocks is None:
            continue
        if not isinstance(blocks, list):
            raise ValueError
        for b in blocks:
            if b["_type"] != "block" or not all(c["_type"] == "span" for c in b["children"]):
                raise ValueError
            line = "".join(c["text"] for c in b["children"]).strip()
            if line:
                result.append(text(line))
    return result


def minutes(value):
    match = re.fullmatch(r"(0?[1-9]|1[0-2]):([0-5][0-9])\s*([ap]m)", text(value), re.I)
    if not match:
        raise ValueError
    return (int(match[1]) % 12 + 12 * (match[3].lower() == "pm")) * 60 + int(match[2])


def regular(day):
    if day["isOpen"] is False:
        return "Closed"
    if day["isOpen"] is not True:
        raise ValueError
    periods = [day]
    if day["hasSecondPeriod"] is True:
        periods.append(day["secondPeriod"])
    elif day["hasSecondPeriod"] is not False and day["hasSecondPeriod"] is not None:
        raise ValueError
    output = []
    previous = 0
    for part in periods:
        start, end = text(part["openTime"]), text(part["closeTime"])
        if minutes(start) < previous or minutes(start) >= minutes(end):
            raise ValueError
        previous = minutes(end)
        output.append(f"{start} – {end}")
    return ", ".join(output)


def printed_periods(day):
    """Keep the original labels separate when the full timetable is ambiguous."""
    if not isinstance(day, dict) or day.get("isOpen") is not True:
        return []
    parts = [day]
    if day.get("hasSecondPeriod") is True:
        parts.append(day.get("secondPeriod"))

    def printed_time(part, key):
        try:
            value = text(part[key])
            minutes(value)
            return value
        except (ValueError, KeyError, TypeError):
            return None

    labels = []
    for part in parts:
        start, end = printed_time(part, "openTime"), printed_time(part, "closeTime")
        labels.append(f"{start or 'unknown'} – {end or 'unknown'}" if start or end else "unknown period")
    return labels


def special(entry):
    day = date.fromisoformat(entry["date"]).isoformat()
    if entry["isOpen"] is True:
        hours = text(entry["openHours"])
    elif entry["isOpen"] is False:
        hours = "Closed"
    else:
        raise ValueError
    return dict(date=day, hours=hours)


def postcode(address):
    # Some addresses end in NSW 2xxx, 2xxx NSW or include a trailing location note.
    match = re.search(r"(?:,\s*|\bNSW\s+)([0-9]{4})(?:,?\s+NSW)?(?:\s*\([^)]*\))?$", address, re.I)
    return match[1] if match else None


def detail(item, title, address, link):
    unknown = []

    def read(field, getter):
        try:
            return getter()
        except (ValueError, KeyError, TypeError):
            unknown.append(field)
            return None

    closed = item.get("isTemporarilyClosed")
    if "isTemporarilyClosed" not in item or (closed is not None and type(closed) is not bool):
        unknown.append("temporary closure flag")
        closed = None
    features = read("features", lambda: [text(f["title"]) for f in item["features"]])
    partner = read("voucher information", lambda: text(item["redemptionPartner"])
                   if item["redemptionPartner"] is not None else None)
    partner_title = read("voucher label", lambda: text(item["redemptionPartnerTitle"])) if item.get(
        "redemptionPartnerTitle") is not None else None
    hours, unverified = {}, {}
    for key in DAYS:
        hours[key] = read(key, lambda: regular(item["timetable"][key]))
        if hours[key] is None and isinstance(item.get("timetable"), dict):
            periods = printed_periods(item["timetable"].get(key))
            if periods:
                unverified[key] = periods

    exceptions = item.get("specialTradingHours")
    skipped = []
    if "specialTradingHours" not in item or (exceptions is not None and not isinstance(exceptions, list)):
        unknown.append("special hours")
        specials = None
    else:
        specials = []
        for pos, entry in enumerate(exceptions or [], 1):
            try:
                specials.append(special(entry))
            except (ValueError, KeyError, TypeError):
                label = entry.get("date") if isinstance(entry, dict) else None
                skipped.append(f"special hours {pos} ({label})" if isinstance(label, str) else f"special hours {pos}")
        unknown.extend(skipped)
    return dict(name=title, address=address, url=link, point_type=read("type", lambda: text(item["type"]["title"])),
                temporary_closure_flag=closed, notices=read("notices", lambda: notices(item)),
                special_hours=specials, skipped_special_hours=skipped, skipped_special_hours_count=len(skipped),
                regular_hours=hours, unverified_periods=unverified, features=features,
                voucher_redemption=partner, voucher_label=partner_title, unknown=unknown)


def select(entries, args, meta):
    slugs = Counter(x["slug"].strip() for x in entries if isinstance(x, dict) and isinstance(x.get("slug"), str))
    matches, skipped = [], []
    for pos, item in enumerate(entries, 1):
        try:
            title, address, slug = text(item["title"]), text(item["address"]), text(item["slug"])
            if not re.fullmatch("[a-zA-Z0-9-]+", slug) or slugs[slug] != 1:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            name = item.get("title") if isinstance(item, dict) else None
            label = f"point {pos} ({name})" if isinstance(name, str) and name.strip() else f"point {pos}"
            skipped.append(f"{label}: unknown name, address or ambiguous link")
            continue
        if args.postcode:
            code = postcode(address)
            if code is None:
                skipped.append(f"{title}: no readable postcode")
            if code != args.postcode:
                continue
        elif not any(args.search in plain(value) for value in (title, address)):
            continue
        matches.append((item, title, address, URL + "/" + slug))
    matches.sort(key=lambda x: (x[1].casefold(), x[3]))
    start = (args.page - 1) * PAGE_SIZE
    rows = [detail(*fields) for fields in matches[start:start+PAGE_SIZE]]
    meta.update(latest_data=None, scope=NOTE, source_total=len(entries), total=len(matches),
                page=args.page, returned=len(rows), skipped=skipped, skipped_count=len(skipped),
                partial=bool(skipped or any(r["unknown"] for r in rows)),
                next_page=args.page+1 if start+PAGE_SIZE < len(matches) else None,
                paging_complete=len(matches) == len(rows))
    if not rows:
        if not matches and skipped:
            return error_envelope(6, "No verified match in incomplete points", meta)
        message = "Page outside matching points" if matches else "No matching point in the searchable listings"
        if skipped:
            message += f". {len(skipped)} unsearchable points. Coverage incomplete"
        return error_envelope(2, message, meta)
    return result_envelope(rows, meta)


def lookup(argv):
    meta = provenance(URL, OWNER, licence="NSW EPA website terms")
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--search", help="literal text in a name or address, at least two letters")
    group.add_argument("--postcode", help="four digits as printed in the address")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.page < 1:
            raise ValueError("Page must be positive")
        if args.search is not None:
            args.search = plain(args.search)
            if sum(c.isalpha() for c in args.search) < 2:
                raise ValueError("Search requires at least two letters")
        elif not re.fullmatch("[0-9]{4}", args.postcode):
            raise ValueError("Expected a four digit postcode")
    except ValueError as exc:
        return error_envelope(2, str(exc), meta)
    try:
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"returnandearn.org.au"}, timeout=25, max_bytes=16000000)
        if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Unexpected redirect from the requested page")
        page = raw.decode("utf-8")
        return select(points(page), args, provenance(URL, OWNER, licence=meta["licence"]))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, TypeError, IndexError, KeyError):
        return error_envelope(6, "Cannot verify the Return and Earn map. Check the source directly.", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"], m["scope"])
        print("Page", m["page"], m["returned"], "of", m["total"], "matches from", m["source_total"], "points")
        if m["next_page"]:
            print("Next page", m["next_page"])
        if m["skipped_count"]:
            print("Skipped points", m["skipped_count"])
        for issue in m["skipped"]:
            print("Partial:", issue)
        for r in data["results"]:
            print(r["name"], r["point_type"] or "type unknown", r["address"], r["url"], sep=" | ")
            if r["temporary_closure_flag"]:
                print("TEMPORARILY CLOSED")
            for note in r["notices"] or []:
                print(note)
            for special in r["special_hours"] or []:
                print(special["date"], special["hours"])
            print("Regular hours", " / ".join(k[:3] + " " + (v or "unknown") for k, v in r["regular_hours"].items()))
            for day, labels in r["unverified_periods"].items():
                print(day, "unverified map periods (incomplete or ambiguous):", ", ".join(labels))
            if r["skipped_special_hours_count"]:
                print("Skipped dated exceptions", r["skipped_special_hours_count"])
            print("Features", ", ".join(r["features"] or []) or "unknown")
            if r["voucher_redemption"]:
                print(r["voucher_label"] or "Voucher redemption", r["voucher_redemption"])
            if r["unknown"]:
                print("Partial. Unknown", ", ".join(r["unknown"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
