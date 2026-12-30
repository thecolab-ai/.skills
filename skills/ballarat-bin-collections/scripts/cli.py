#!/usr/bin/env python3
"""Read scheduled Ballarat bin dates for a street or a specific property."""
import argparse
import html
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.ballarat.vic.gov.au"
API = "https://data.ballarat.vic.gov.au/api/explore/v2.1/catalog/datasets/waste-collection-days"
ZONE = "Australia/Melbourne"
PAGE = 100
DATES = ("nextwaste", "nextrecycle", "nextgreen", "next_glass")
FIELDS = ("collection_day", "zone", *DATES)
NOTE = ("Regular schedule only. Holiday and disruption changes are excluded. "
        "Check www.ballarat.vic.gov.au for notices. Missing dates are unknown.")


class InputError(Exception):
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


def name(value):
    value = " ".join(value.split())
    key = plain(value)
    if len(value) > 100 or not re.fullmatch(r"[a-z0-9 .]{1,100}", key) or not any(c.isalpha() for c in key):
        raise InputError("Use full street and suburb names without wildcards")
    return value


def street_filter(street):
    # The portal compares literal strings. Its street list uses O' prefixes
    # and spaced hyphens between place names, e.g. Ballarat - Carngham Road.
    key = plain(street)
    variants = {key}
    literal = street.lower().replace("’", "'")
    if re.fullmatch(r"[a-z0-9 .'-]+", literal):
        variants.add(literal)
    if key.startswith("o") and len(key) > 1 and key[1].isalpha():
        variants.add("o'" + key[1:])
    words = key.split()
    for i in range(1, len(words) - 1):
        variants.add(" ".join(words[:i] + ["-"] + words[i:]))
    return "(" + " OR ".join(f'lower(street) = "{v}"' for v in sorted(variants)) + ")"


def number_key(value):
    value = re.sub(r"[\u2010-\u2015\u2212]", "-", value)
    return re.sub(r"\s*([/-])\s*", r"\1", value.strip()).lower()


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--street", required=True, type=name)
    parser.add_argument("--suburb", required=True, type=name)
    parser.add_argument("--number", help="exact number, including unit or range if listed")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.number is not None:
        args.number = number_key(args.number)
        if not re.fullmatch(r"[0-9]+[a-zA-Z]?(?:[/-][0-9]+[a-zA-Z]?){0,2}", args.number):
            raise InputError("Use a street number, unit/number or range")
    return args


def unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return record


def get(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000,
                                        accept="application/json,*/*", expect_json=True)
    source, target = urlsplit(url), urlsplit(final)
    if (target._replace(query="", fragment="") != source._replace(query="")
            or sorted(parse_qsl(target.query, keep_blank_values=True)) !=
            sorted(parse_qsl(source.query, keep_blank_values=True))):
        raise ValueError("Unexpected Ballarat dataset or query redirect")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)


def records(args, meta):
    where = f'{street_filter(args.street)} AND lower(suburb) = "{plain(args.suburb)}"'
    expected = {"street": plain(args.street), "suburb": plain(args.suburb)}
    seen = set()
    total = None
    offset = 0
    while True:
        params = dict(where=where, order_by="propnum", limit=PAGE, offset=offset)
        url = API + "/records?" + urlencode(params)
        if not offset:
            meta["source_url"] = url
        data = get(url)
        if not isinstance(data, dict) or set(data) != {"total_count", "results"}:
            raise ValueError("Unexpected street response or pagination")
        count = data["total_count"]
        if total is None:
            total = count
        rows = data["results"]
        if (type(count) is not int or count != total or not 0 <= total <= 2000 or not isinstance(rows, list)
                or len(rows) != min(PAGE, total - offset)):
            raise ValueError("Incomplete, oversized or changed street listing")
        for r in rows:
            if not isinstance(r, dict):
                yield None
                continue
            # A conflicting name still invalidates the filter on an incomplete row.
            missing_name = False
            for field, wanted in expected.items():
                actual = plain(r[field]) if isinstance(r.get(field), str) else ""
                if actual and actual != wanted:
                    raise ValueError("Inconsistent address in street results")
                if not actual:
                    missing_name = True
            key = r.get("propnum")
            if not isinstance(key, str) or not key.strip():
                yield None
                continue
            if key in seen:
                raise ValueError("Repeated property across pages")
            seen.add(key)
            yield None if missing_name else r
        offset += len(rows)
        if offset == total:
            meta.update(paging_complete=True, street_records=total)
            return


def schedule(row, today):
    for k in FIELDS:
        if row[k] is not None and (not isinstance(row[k], str) or not row[k].strip()):
            raise ValueError("Invalid collection detail")
    for key in DATES:
        if row[key] is not None:
            day = date.fromisoformat(row[key])
            if day.isoformat() != row[key] or not 0 <= (day - today).days <= 35:
                raise ValueError("Stale or unexpected next collection date")
    if all(row[k] is None for k in DATES):
        raise ValueError("No dates available for a matching property")
    return tuple(row[k] for k in FIELDS)


def read(argv, now=None):
    meta = provenance(API, "City of Ballarat", licence="CC BY 3.0 Australia")
    try:
        args = arguments(argv)
        now = now or datetime.now(timezone.utc)
        today = now.astimezone(ZoneInfo(ZONE)).date()
        info = get(API)
        if not isinstance(info, dict) or info.get("data_visible", True) is not True or "error" in info:
            raise ValueError("Dataset unavailable")
        if info["dataset_id"] != "waste-collection-days":
            raise ValueError("Wrong dataset")
        updated = datetime.fromisoformat(info["metas"]["default"]["data_processed"].replace("Z", "+00:00"))
        if updated.utcoffset() is None or updated > now + timedelta(minutes=5):
            raise ValueError("Future or invalid daily dataset time")
        groups = Counter()
        skipped = []
        for position, row in enumerate(records(args, meta), 1):
            address = row.get("address") if row else None
            lines = address.splitlines() if isinstance(address, str) else []
            if not lines or not lines[0].strip():
                skipped.append(position)
                continue
            if args.number is not None:
                # Keep unit and range separators distinct from spaces in a street name.
                parts = number_key(lines[0]).split(maxsplit=1)
                if len(parts) != 2 or parts[0] != args.number or plain(parts[1]) != plain(args.street):
                    continue
            try:
                groups[schedule(row, today)] += 1
            except (KeyError, ValueError):
                skipped.append(position)
        meta.update(partial=bool(skipped), skipped_count=len(skipped), skipped_positions=skipped)
        if not groups and meta["street_records"]:
            if skipped:
                raise ValueError("No verifiable schedules. Some addresses or dates could not be verified.")
            raise InputError("No exact match. Check full street, suburb and unit or number. Service unknown.")
        results = [dict(zip(FIELDS, key), property_count=n) for key, n in groups.items()]
        missing = any(r[k] is None for r in results for k in DATES)
        note = NOTE
        if now - updated > timedelta(hours=36):
            note += " Dataset over 36 hours old. Confirm collection dates with the council."
        if skipped:
            note += (f" Partial results. Skipped {len(skipped)} records at positions {skipped}"
                     " with missing, invalid or stale property or schedule data.")
        if not results:
            note += " None listed for this street and suburb. Service unknown."
        elif args.number is None:
            note += " Street summary only. Individual addresses can differ."
        elif sum(groups.values()) > 1:
            note += " Multiple property records match this address."
        meta.update(street=args.street, suburb=args.suburb, number_filter=args.number is not None,
                    matched_properties=sum(groups.values()), schedules=len(results), dates_missing=missing,
                    latest_data=updated.isoformat(), time_zone=ZONE, local_date=today.isoformat(), note=note)
        return result_envelope(results, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Melbourne time zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source request failed: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Invalid Ballarat schedule: {exc}", meta)


def main(argv):
    data = read(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"City of Ballarat | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['street']}, {meta['suburb']} | {meta['matched_properties']} matched | {ZONE}")
        print(f"Processed {meta['latest_data']} | {meta['note']}")
        for r in data["results"]:
            print(f"{r['property_count']} listed | day {r['collection_day'] or 'unknown'} | zone {r['zone'] or 'unknown'}")
            print(" | ".join(f"{label} {r[key] or 'unknown'}" for label, key in
                             zip(("Waste", "Recycling", "Green", "Glass"), DATES)))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
