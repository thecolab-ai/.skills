#!/usr/bin/env python3
"""Find events in the NZ Running calendar for personal use."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

URL = "https://www.nzrunning.co.nz/events"
OWNER = "NZ Running"
NOTE = ("Personal use only. Directory dates and status may change. Update date, "
        "organiser confirmation, availability and coverage beyond this list unknown.")


def fetch_text(url):
    raw, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=["www.nzrunning.co.nz"], timeout=16, max_bytes=4500000)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source")
    return raw.decode("utf-8", "replace")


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
    # Keep the conjunction distinct from the ending of words such as Island.
    return " ".join(re.sub(r"\band\b|&", " & ", plain(text)).split())


def label(value):
    if not isinstance(value, str) or not value.strip() or value.startswith("$") or "\ufffd" in value or len(value) > 250:
        raise ValueError("Missing or unexpected listing text")
    return " ".join(value.split())


def day(text):
    if date.fromisoformat(text).isoformat() != text:
        raise ValueError("Unexpected race date")
    return text


def event(item):
    ed = item["currentEdition"]
    if (item["isTest"] is not False or item["countryCode"] != "nz" or ed["timeZone"] != "Pacific/Auckland"
            or ed["status"] not in ("scheduled", "cancelled") or not isinstance(ed["races"], list)
            or not re.fullmatch("[a-z0-9-]+", item["slug"])):
        raise ValueError("Unexpected event type, status or link")
    start = day(ed["startDate"])
    end = day(ed["endDate"]) if ed["endDate"] is not None else None
    if end and end < start:
        raise ValueError("Reversed date range")
    row = dict(name=label(item["name"]), city=label(item["cityName"]), start_date=start, end_date=end,
               listing_status=ed["status"], races=[label(r["name"]) for r in ed["races"]] or None,
               url=URL + "/" + item["slug"])
    for key, source in (("venue", "venueName"), ("surface", "surface")):
        value = item.get(source)
        try:
            row[key] = label(value) if value not in (None, "") else None
        except ValueError:
            row[key] = None
            row.setdefault("unreadable_fields", []).append(key)
    return row


def calendar(page, skipped=None):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if re.search(r"<(?:title|h1)\b[^>]*>[^<]*\b(?:maintenance|unavailable|access denied|unable to load)\b",
                 page, re.I):
        raise ValueError("Source unavailable")
    if (f'rel="canonical" href="{URL}"' not in page or "</html>" not in page
            or re.search(r"""\brel\s*=\s*['"]?next\b|[?&]page=\d""", page, re.I)):
        raise ValueError("Unexpected or paged calendar")
    # JSON-LD only previews the list. Validate the public page's full event array
    # against the ItemList count without executing any scripts.
    blocks = re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S)
    listing, = [b for b in map(json.loads, blocks) if b.get("@type") == "ItemList"]
    count = listing["numberOfItems"]
    chunks = re.findall(r'self\.__next_f\.push\((\[1,.*?\])\)</script>', page)
    payload = "".join(json.loads(chunk)[1] for chunk in chunks)
    _, data = payload.split('"events":')
    items, _ = json.JSONDecoder().raw_decode(data)
    if type(count) is not int or count < 0 or not isinstance(items, list) or len(items) != count:
        raise ValueError("Calendar count mismatch")
    if not count:
        visible = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
        if (listing.get("itemListElement", []) != [] or listing.get("next") or listing.get("error")
                or re.search(r"unavailable|unable to load|failed to load|maintenance|access denied", visible, re.I)):
            raise ValueError("Conflicting empty calendar")
        return []
    rows = []
    for index, item in enumerate(items, 1):
        try:
            rows.append(event(item))
        except (ValueError, KeyError, TypeError):
            if skipped is not None:
                name = item.get("name") if isinstance(item, dict) else None
                skipped.append(name if isinstance(name, str) and name.strip() else f"event #{index}")
    if not rows:
        raise ValueError("No verifiable events")
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Duplicate event")
    return rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="Part of the event name")
    parser.add_argument("--city", help="Full listed city or locality")
    parser.add_argument("--on", help="NZ date within the listed event span (YYYY-MM-DD)")
    parser.add_argument("--json", action="store_true")
    url = URL
    skipped = []
    try:
        args = parser.parse_args(argv)
        for text in (args.name, args.city):
            if text is not None and not any(c.isalnum() for c in text):
                raise Invalid("Enter nonblank search text")
        if not (args.name or args.city or args.on):
            raise Invalid("Use --name, --city or --on")
        today = datetime.now(NZ).date().isoformat()
        if args.on is not None:
            try:
                if day(args.on) < today:
                    raise ValueError
            except ValueError:
                raise Invalid("Use YYYY-MM-DD for today or later in New Zealand") from None
        page = fetch_text(URL)
        listed = calendar(page, skipped)
        if listed and all((r["end_date"] or r["start_date"]) < today for r in listed):
            raise ValueError("Calendar has only past events")
        name, city = plain(args.name), plain(args.city)
        alt_name, alt_city = fold(args.name), fold(args.city)
        rows, literal = [], []
        for r in listed:
            end = r["end_date"] or r["start_date"]
            if end < today or (args.on and not r["start_date"] <= args.on <= end):
                continue
            if name in plain(r["name"]) and (not city or city == plain(r["city"])):
                literal.append(r)
            elif alt_name not in fold(r["name"]) or (alt_city and alt_city != fold(r["city"])):
                continue
            rows.append(r)
        if not rows and skipped:
            raise ValueError("Incomplete calendar. Cannot establish a match")
        if listed and not rows:
            raise Invalid("No matching upcoming listings. Check the name, locality or date.")
        warning = NOTE if listed else "No events listed. Other races unknown. " + NOTE
        if len(rows) > 10 and 0 < len(literal) <= 10:
            warning += (f" Showing only the original spelling of 'and' or '&'. "
                        f"Both spellings match {len(rows)} events. Narrow by city or date.")
            rows = literal
        if len(rows) > 10:
            raise Invalid(f"{len(rows)} matches. Narrow to ten or fewer using the name, city or date.")
        if any("unreadable_fields" in r for r in rows):
            warning += " Some venue or surface fields could not be read."
        meta = provenance(URL, OWNER, latest_data=max((r["end_date"] or r["start_date"] for r in rows), default=None))
        meta.update(listed=len(listed) + len(skipped), returned=len(rows), paging_complete=True,
                    partial=True, warning=warning, as_of=today, time_zone="Pacific/Auckland")
        result = result_envelope(rows, meta)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify running calendar: {exc}"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if skipped:
        result["meta"].update(skipped=skipped, skipped_count=len(skipped))
        if "--json" not in argv:
            print(f"Skipped {len(skipped)} events:", ", ".join(skipped), file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']} | {len(rows)}/{meta['listed']} | Pacific/Auckland")
        print(meta["warning"])
        for r in rows:
            span = r["start_date"] + (" to " + r["end_date"] if r["end_date"] else "")
            print(r["listing_status"].upper(), span, r["name"], r["city"], r["url"], sep=" | ")
            print("Listed venue:", r["venue"] or "unknown", "| Surface:", r["surface"] or "unknown")
            print("Event race labels:", " | ".join(r["races"] or ["unknown"]))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
