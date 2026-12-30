#!/usr/bin/env python3
"""Look up City of Greater Geelong indigenous plants."""
import html
import re
import unicodedata
import argparse
import json
from collections import Counter
from urllib.parse import parse_qs, urlencode, urlsplit
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.geelongdataexchange.com.au"
OWNER = "City of Greater Geelong"
SLUG = "indigenous-plant-database"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/{SLUG}"
MIN_PLANTS = 250
SCALARS = ("botanical_name", "common_name", "category_plant_type", "height_m", "width_m")
DETAILS = ("category_plant_type_detail", "height_x_width_as_listed")
TAGS = ("zone", "characteristics", "nursery", "nursery_special_order", "place_to_plant")
NOTICE = ("Council listings only. Nursery and special order labels can differ or overlap. "
          "Missing tags are unknown. Stock, permission and suitability unverified. "
          "The council's metre fields and original dimensions can differ.")


def age_warning(days):
    return " This plant dataset is over 366 days old. Check for updates." if days > 366 else ""


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def norm(value):
    return " ".join(value.replace("’", "'").casefold().split())


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--name", type=plain, help="part of botanical or common name")
    p.add_argument("--zone", type=plain, help="exact plant zone tag")
    p.add_argument("--trait", type=plain, help="exact characteristic tag")
    p.add_argument("--type", type=plain, help="exact main plant category")
    p.add_argument("--place", type=plain, help="exact place to plant tag")
    p.add_argument("--nursery", type=plain, help="part of nursery or special order label")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    filters = (args.name, args.zone, args.trait, args.nursery, args.type, args.place)
    if not any(filters) or "" in filters:
        p.error("provide a nonempty --name, --zone, --trait, --type, --place or --nursery")
    if args.offset < 0 or not 1 <= args.limit <= 50:
        p.error("use a nonnegative offset and limit 1–50")
    return args


def field(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value or not value.isprintable():
        raise ValueError("invalid plant label")
    return value.strip()


def record(raw):
    row = {k: field(raw[k]) for k in SCALARS}
    for key in DETAILS:
        row[key] = field(raw[key]) if raw.get(key) is not None else None
    for key in TAGS:
        values = raw.get(key) if key == "place_to_plant" else raw[key]
        if values is None and key != "zone":
            row[key] = None
        elif not isinstance(values, list) or not values:
            raise ValueError("missing or changed plant tags")
        else:
            row[key] = [field(s) for s in values]
    return row


def unique_fields(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("Conflicting or repeated JSON fields")
    return values


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=16, max_bytes=800_000,
                                        accept="application/json,*/*", expect_json=True)
    expected, actual = urlsplit(url), urlsplit(final)
    params = parse_qs(actual.query, keep_blank_values=True, errors="strict")
    if (actual.scheme != expected.scheme or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path
            or params != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested path or query")
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    if isinstance(data, dict) and ({"error", "errors", "next", "next_page"} & data.keys()
                                   or data.get("data_visible", True) is not True
                                   or data.get("status") in ("maintenance", "unavailable", "error")):
        raise ValueError("Unavailable or incomplete council data")
    return data


def listing():
    catalog = fetch(URL)
    info = catalog["metas"]["default"]
    count = info["records_count"]
    if catalog["dataset_id"] != SLUG or info["publisher"] != OWNER or type(count) is not int or (count != 0 and count < MIN_PLANTS):
        raise ValueError("changed dataset or unexpectedly few plant records")
    if "has_records" in catalog and catalog["has_records"] is not bool(count):
        raise ValueError("Conflicting plant catalogue count")
    stamp = datetime.fromisoformat(info["data_processed"].replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp > datetime.now(timezone.utc):
        raise ValueError("undated, stale or future plant dataset")
    raw = fetch(URL + "/exports/json?" + urlencode({"select": ",".join(SCALARS + DETAILS + TAGS)}))
    if not isinstance(raw, list) or len(raw) != count:
        raise ValueError("incomplete plant export")
    # Count names before validation. A broken row can still contradict a valid one.
    counts = Counter(norm(item["botanical_name"]) for item in raw
                     if isinstance(item, dict) and isinstance(item.get("botanical_name"), str))
    plants = []
    skipped = []
    for index, item in enumerate(raw, 1):
        try:
            row = record(item)
            if counts[norm(row["botanical_name"])] > 1:
                raise ValueError("duplicate botanical name")
        except (ValueError, KeyError, TypeError):
            names = (item.get(k) for k in ("botanical_name", "common_name")) if isinstance(item, dict) else ()
            skipped.append(next((n for n in names if isinstance(n, str) and n.strip() and n.isprintable()),
                                f"record {index}"))
            continue
        plants.append(row)
    if raw and not plants:
        raise ValueError("no verifiable plant records")
    return plants, stamp.isoformat(), skipped


def select(plants, args):
    if not plants and not args.offset:
        return [], 0
    rows = plants
    for value, key in [(args.zone, "zone"), (args.trait, "characteristics"), (args.place, "place_to_plant")]:
        if value:
            choices = {t for r in plants for t in (r[key] or [])}
            if value not in {plain(t) for t in choices}:
                raise InvalidInput(f"unknown {key}. Listed labels include " + ", ".join(sorted(choices)))
            rows = [r for r in rows if any(value == plain(t) for t in (r[key] or []))]
    if args.type:
        choices = {r["category_plant_type"] for r in plants}
        if args.type not in {plain(t) for t in choices}:
            raise InvalidInput("unknown type. Listed categories include " + ", ".join(sorted(choices)))
        rows = [r for r in rows if plain(r["category_plant_type"]) == args.type]
    if args.name:
        rows = [r for r in rows if any(args.name in plain(r[k]) for k in ("common_name", "botanical_name"))]
    if args.nursery:
        rows = [r for r in rows if any(args.nursery in plain(t)
                for k in ("nursery", "nursery_special_order") for t in (r[k] or []))]
    rows = sorted(rows, key=lambda r: norm(r["botanical_name"]))
    if args.offset >= len(rows):
        raise InvalidInput("no matching plants or offset outside results")
    return rows[args.offset:args.offset + args.limit], len(rows)


def display(rows, meta):
    print(f"{OWNER} | {URL}\nRetrieved {meta['retrieved_at']} | processed {meta['latest_data']}\n{meta['warning']}")
    print(f"{len(rows)} of {meta['total_count']} matches | offset {meta['offset']} | "
          f"next {meta['next_offset'] if meta['next_offset'] is not None else 'end'}")
    for r in rows:
        print(f"{r['botanical_name']} | {r['common_name']} | {r['category_plant_type']} | "
              f"mature height {r['height_m']} m | width {r['width_m']} m")
        for key in DETAILS:
            if r[key]:
                print("  " + key.replace("_", " ") + " | " + r[key])
        for key in TAGS:
            print("  " + key.replace("_", " ") + " | " + " / ".join(r[key] or ["unknown"]))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    url = URL
    skipped = []
    try:
        args = arguments(argv)
        plants, modified, skipped = listing()
        rows, total = select(plants, args)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput) and not skipped:
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid plant data: "}
        message = prefix.get(code, "") + str(exc)
        if skipped:
            message = f"Incomplete export. Skipped {len(skipped)} plants: " + ", ".join(skipped)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    end = args.offset + len(rows)
    meta = provenance(url, OWNER, licence="No dataset licence stated", latest_data=modified)
    meta.update(total_count=total, returned=len(rows), offset=args.offset, next_offset=end if end < total else None,
                paging_finished=end == total, partial=bool(skipped) or len(rows) < total,
                catalogue_rows=len(plants) + len(skipped), skipped_count=len(skipped), skipped=skipped,
                warning=NOTICE + age_warning((datetime.now(timezone.utc) - datetime.fromisoformat(modified)).days))
    if skipped:
        meta["warning"] += f" Skipped {len(skipped)} plants: " + ", ".join(skipped)
    if not plants:
        meta["warning"] += " None listed in this catalogue. Plant availability unknown."
    if args.json:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
