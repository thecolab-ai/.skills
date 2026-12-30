#!/usr/bin/env python3
"""Read Pathlab's public New Zealand collection facility directory and notices."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

OWNER = "Pathlab"
URL = "https://www.pathlab.co.nz/locations/"
CREDIT = "Pathlab. No open licence identified."
WARNING = ("NZ local hours. Live opening status and schedule update date unknown. "
           "Notices can override usual hours. Relative wording such as TODAY may be stale. "
           "Use dates as printed and confirm with Pathlab.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url):
    raw, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.pathlab.co.nz"}, timeout=16, max_bytes=300000)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source")
    return raw.decode("utf-8", "replace")


def fetch_json(url, max_bytes):
    raw, _, final = nzfetch.fetch_bytes(
        url, accept="application/json,*/*", expect_json=True,
        allowed_hosts={"stockist.co"}, timeout=16, max_bytes=max_bytes)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source")
    return json.loads(raw.decode("utf-8"))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


ADDRESS_WORDS = {"mt": "mount", "rd": "road", "st": "street", "ave": "avenue",
                 "cnr": "corner", "ln": "lane", "tce": "terrace"}


def address_words(value):
    return re.sub(r"[,./()]", " ", plain(value)).split()


def matches(row, terms):
    words = address_words(row["name"] + " " + row["address"])
    # Keep partial matches against the printed spelling as well as expanded forms.
    expanded = {ADDRESS_WORDS.get(word, word) for word in words}
    spellings = set(words) | expanded
    return all(ADDRESS_WORDS.get(term) in expanded or any(term in word for word in spellings)
               for term in terms)


def map_pin(item):
    try:
        lat, lon = (float(str(item[k])) for k in ("latitude", "longitude"))
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            return lat, lon
    except (ValueError, KeyError, OverflowError):
        pass
    return None, None


def clean(value, optional=False):
    if optional and value is None:
        return None
    if not isinstance(value, str) or "\ufffd" in value or "<" in value:
        raise ValueError("unreadable field")
    value = value.strip()
    if not optional and not value:
        raise ValueError("blank field")
    return value or None


def directory(page):
    if not page.rstrip().endswith("</html>") or re.search(
            r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?:\s|["'])|next(?=[\s>]))""", page, re.I):
        raise ValueError("Incomplete or paginated locations page")
    tag, = re.findall(r'<stockist-store-locator data-stockist-widget-tag="(map_[a-z0-9]+)"', page)
    heading, = re.findall(r"<h1\b[^>]*>([^<]+)</h1>", page)
    details, = re.findall(r'<div class="content">(.+?)</div><hr><stockist-store-locator', page, re.S)
    warning = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", details)).split())
    if ("Our Locations" not in heading or "prior to closing" not in heading
            or "CLOSED" not in warning or "public holidays" not in warning):
        raise ValueError("Changed collection or holiday instructions")
    return f"https://stockist.co/api/v1/{tag}/locations/", [clean(html.unescape(heading)), clean(warning)]


def record(item):
    if item["country"] != "New Zealand":
        raise ValueError("unexpected country")
    fields = item["custom_fields"]
    if not isinstance(fields, list) or len(fields) != 1 or fields[0]["name"] != "Open Hours":
        raise ValueError("changed hours fields")
    hours = clean(fields[0]["value"])
    clock = r"(?:(?:0?[1-9]|1[0-2])(?:[.:][0-5]\d)?\s*[ap]m|12 noon)"
    if not re.match(r"(?:closed\b|" + clock + r"\s*[-–]\s*" + clock + r"\s+.+)", hours, re.I):
        raise ValueError("unrecognised hours")
    notice = clean(item["description"], optional=True)
    lines = [clean(item[k], optional=True) for k in ("address_line_1", "address_line_2", "city", "state", "postal_code")]
    if not lines[0] or not (lines[1] or lines[2]) or not re.fullmatch(r"\d{4}", lines[-1] or ""):
        raise ValueError("incomplete address")
    relative = bool(re.search(r"\b(today|tomorrow|yesterday|tonight)\b", (notice or "") + "\n" + hours, re.I))
    lat, lon = map_pin(item)
    return dict(name=clean(item["name"]), address=", ".join(filter(None, lines)), city=lines[2],
                notice=notice, relative_wording=relative, published_hours=hours, latitude=lat, longitude=lon)


def parse(overview, records):
    if (not isinstance(overview, dict) or "next" in overview or not isinstance(overview.get("i"), list)
            or overview.get("m") != [] or not isinstance(records, list)
            or not records or len(overview["i"]) != len(records)):
        raise ValueError("Incomplete Pathlab map export")
    ids = Counter(r["id"] for r in records if isinstance(r, dict) and isinstance(r.get("id"), str))
    rows, skipped = [], []
    for pos, item in enumerate(records, 1):
        try:
            if not isinstance(item, dict) or ids[clean(item["id"])] != 1:
                raise ValueError("invalid or duplicate location")
            rows.append(record(item))
        except (KeyError, TypeError, ValueError) as exc:
            name = item.get("name") if isinstance(item, dict) else None
            skipped.append(dict(position=pos, name=name if isinstance(name, str) else None, reason=str(exc)))
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--find", help="words in facility name and address, ignoring case and macrons")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        terms = address_words(args.find)
        if args.find is not None and not any(c.isalnum() for term in terms for c in term):
            raise Invalid("Enter a facility name or address")
        page = fetch_text(URL)
        base, notes = directory(page)
        overview = fetch_json(base + "overview.js", 100000)
        records = fetch_json(base + "all", 800000)
        rows, skipped = parse(overview, records)
        results = [r for r in rows if matches(r, terms)]
        relative = [r["name"] for r in results if r["relative_wording"]]
        meta = provenance(URL, OWNER, licence=CREDIT)
        meta.update(map_url=base + "all", timezone="Pacific/Auckland", updated_date=None,
                    retrieval_date_nz=datetime.now(NZ).date().isoformat(), warning=WARNING,
                    collection_notes=notes, total=len(records), returned=len(results),
                    partial=bool(skipped or relative), relative_notices=relative,
                    skipped_count=len(skipped), skipped=skipped, paging_complete=True)
        if not results:
            if skipped:
                return error_envelope(6, "No verified match in incomplete directory", meta)
            return error_envelope(2, "No matching Pathlab name or address", meta)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Pathlab directory: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"], "NZ date", m["retrieval_date_nz"])
        print(m["warning"], *m["collection_notes"], sep="\n")
        print(m["returned"], "of", m["total"], "facilities. Full export.")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
            if m["relative_notices"]:
                print("Potentially stale wording at", *m["relative_notices"])
        for row in data["results"]:
            print(row["name"], "|", row["address"])
            if row["latitude"] is not None:
                print("Map pin (latitude, longitude)", row["latitude"], row["longitude"])
            print("Published notice", row["notice"] or "unlisted")
            print("Published hours", row["published_hours"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
