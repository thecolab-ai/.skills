#!/usr/bin/env python3
"""Read Greater Geelong street and park tree inventory or removal records."""
import argparse
import html
import unicodedata
import json
import re
from urllib.parse import parse_qs, urlencode, urlsplit
import sys
from datetime import datetime, timezone
from pathlib import Path

from provenance import error_envelope, parse_bbox, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.geelongdataexchange.com.au"
OWNER = "City of Greater Geelong"
INVENTORY = "plaprodplacestreepoints_prod"
REMOVED = "trees-removed"
BASE = f"https://{HOST}/api/explore/v2.1/catalog/datasets/"
URL = BASE + INVENTORY
FIELDS = "tree_id,address,suburb,genus,species,common,unittype,age,plant_year,health,structure,geo_point_2d"
WARNING = ("STREET and PARK records only. IDs may repeat. Record counts, not distinct trees. "
           "Condition dates unknown. No current safety or presence check. Boxes exclude unknown pins.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def label(value):
    text = plain(value).upper()
    if value.count('"') % 2 or not re.fullmatch(r"[A-Z][A-Z .]{0,80}", text):
        raise argparse.ArgumentTypeError("expected a tree label")
    return text


def age_warning(days):
    return " The tree layer is over 90 days old. Check for updates." if days > 90 else ""


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--removed", action="store_true", help="query removal records instead of inventory")
    p.add_argument("--id", type=int, help="numeric tree id")
    p.add_argument("--suburb", type=label, help="exact suburb")
    p.add_argument("--genus", type=label, help="exact genus")
    p.add_argument("--common", type=label, help="exact common name, e.g. River Red Gum")
    p.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--format", choices=("json", "geojson"))
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not any((args.id, args.suburb, args.bbox, args.genus, args.common)):
        p.error("provide a tree id, suburb, genus, common name or map area")
    if args.id is not None and not 1 <= args.id <= 2147483647:
        p.error("expected a positive tree id")
    if not 1 <= args.limit <= 100 or not 0 <= args.offset < 10000:
        p.error("expected limit 1–100 and offset 0–9999")
    return args


def matching_labels(url, field, value):
    # Explore equality is punctuation-sensitive. Resolve council spellings
    # (including spaced and unspaced hyphens) before requesting a page.
    query = dict(select=f"{field},count(*) as n", group_by=field, limit=2500,
                 where="unittype in ('STREET','PARK')")
    labels = fetch(url + "/exports/json?" + urlencode(query))
    if not isinstance(labels, list) or not 0 < len(labels) < query["limit"]:
        raise ValueError("Incomplete tree labels")
    matches = []
    for row in labels:
        name = row[field]
        if (type(row["n"]) is not int or row["n"] <= 0
                or name is not None and not isinstance(name, str)):
            raise ValueError("Changed tree labels")
        if plain(name) == plain(value):
            if not re.fullmatch(r"[A-Za-z .'-]{1,100}", name):
                raise ValueError("Unsupported tree label")
            matches.append(name)
    return matches or [value]


def parameters(args):
    clauses = ["unittype in ('STREET','PARK')"]
    if args.id:
        clauses.append(f"tree_id={args.id}")
    for key in ("suburb", "genus", "common"):
        value = getattr(args, key)
        if not value:
            continue
        if key == "common" or (key == "genus" and " " in value):
            url = BASE + (REMOVED if args.removed else INVENTORY)
            names = matching_labels(url, key, value)
            clauses.append(f"{key} in (" + ",".join(f'"{name}"' for name in names) + ")")
        else:
            clauses.append(f'{key}="{value}"')
    if args.bbox:
        w, s, e, n = args.bbox
        clauses.append(f"in_bbox(geo_point_2d,{s},{w},{n},{e})")
    fields = FIELDS + (",objectid,edit_date,arch_descr" if args.removed else ",height_range")
    return dict(select=fields, where=" and ".join(clauses), offset=args.offset,
                limit=min(args.limit, 10000 - args.offset),
                order_by="tree_id,objectid" if args.removed else "tree_id,point_x,point_y")


class FilterMismatch(Exception):
    """A dropped upstream predicate invalidates the entire page."""


def record(raw, args):
    if not isinstance(raw, dict):
        raise ValueError("invalid tree record")
    # Check readable predicates before parsing unrelated fields. A malformed
    # year, for example, cannot explain a tree from a different suburb.
    for key in ("suburb", "genus", "common"):
        wanted = getattr(args, key)
        if not wanted or key not in raw:
            continue
        value = raw[key]
        if value is None or (isinstance(value, str) and value.strip() and plain(wanted) != plain(value)):
            raise FilterMismatch("record outside filter")
    number = raw["tree_id"]
    if type(number) is not int:
        raise ValueError("invalid tree id")
    if (args.id and number != args.id) or raw["unittype"] not in ("STREET", "PARK"):
        raise FilterMismatch("unexpected tree id or category")
    lon, lat = coordinates(raw["geo_point_2d"], args.bbox)
    extra = ["arch_descr", "edit_date"] if args.removed else ["height_range"]
    row = dict(tree_id=number, unit=raw["unittype"])
    for key in ["address", "suburb", "common", "genus", "species", "age", "health", "structure", "plant_year", *extra]:
        value = raw[key]
        if value is not None and (not isinstance(value, str) or not value.strip() or "\ufffd" in value):
            raise ValueError("invalid tree field")
        if value is not None and key in ("plant_year", "edit_date") and not re.fullmatch("[0-9]{4}", value):
            raise ValueError("changed year field")
        row[key] = None if key == "address" and value == "NOT AVAIL" else value
    if args.removed:
        if type(raw["objectid"]) is not int:
            raise ValueError("invalid removal record id")
        row["objectid"] = raw["objectid"]
        row["edit_year"] = row.pop("edit_date")
    return dict(row, longitude=lon, latitude=lat)


def coordinates(point, bbox):
    lon = lat = None
    if point is not None:
        lon, lat = point["lon"], point["lat"]
        if not (143 < lon < 146 and -39 < lat < -37):
            raise ValueError("unexpected tree point")
    if bbox:
        w, s, e, n = bbox
        if lon is None or not (w <= lon <= e and s <= lat <= n):
            raise FilterMismatch("record outside requested area")
    return lon, lat


def unique_fields(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("Conflicting or repeated JSON fields")
    return values


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=16, max_bytes=300_000,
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


def lookup(args, url):
    dataset = fetch(url)
    info = dataset["metas"]["default"]
    if BASE + dataset["dataset_id"] != url or info["publisher"] != OWNER:
        raise ValueError("unexpected tree dataset")
    stamp = datetime.fromisoformat(info["data_processed"].replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp > datetime.now(timezone.utc):
        raise ValueError("undated, stale or future tree layer")
    params = parameters(args)
    data = fetch(url + "/records?" + urlencode(params))
    total, rows = data["total_count"], data["results"]
    if total == 0 and set(data) != {"total_count", "results"}:
        raise ValueError("Unconfirmed empty council response")
    if type(total) is not int or total < 0 or not isinstance(rows, list) or len(rows) != min(params["limit"], max(0, total - args.offset)):
        raise ValueError("incomplete tree page")
    if args.offset and not rows:
        raise InvalidInput("offset beyond results")
    if args.removed:
        ids = [r["objectid"] for r in rows if isinstance(r, dict) and type(r.get("objectid")) is int]
        if len(set(ids)) != len(ids):
            raise ValueError("repeated removal record")
    trees, skipped = [], []
    for pos, raw in enumerate(rows, args.offset + 1):
        try:
            trees.append(record(raw, args))
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            raw = raw if isinstance(raw, dict) else {}
            common, number, oid = raw.get("common"), raw.get("tree_id"), raw.get("objectid")
            skipped.append(dict(position=pos, name=common if isinstance(common, str) and common else f"Row {pos}",
                                tree_id=number if type(number) is int else None,
                                objectid=oid if type(oid) is int else None, reason=str(exc)))
    if skipped and not trees:
        raise ValueError("No verifiable trees on this page")
    end = args.offset + len(rows)
    meta = provenance(url, OWNER, licence=info["license"] or "No licence stated", latest_data=stamp.isoformat())
    warning = WARNING + age_warning((datetime.now(timezone.utc) - stamp).days)
    if args.removed:
        warning += " Edit year only. Removal date unknown."
    if total > 10000:
        warning += " Only the first 10,000 records can be paged. Narrow by suburb or box."
    if skipped:
        warning += f" Skipped {len(skipped)} malformed records on this page."
    if not rows:
        warning += " No matching trees listed. Tree presence or removal unknown."
    meta.update(source_table="Trees removed" if args.removed else "Trees", warning=warning,
                total_count=total, returned=len(trees), offset=args.offset, next_offset=end if end < min(total, 10000) else None,
                skipped_count=len(skipped), skipped=skipped, window_limited=total > 10000,
                partial=len(trees) < total, paging_finished=end == total)
    return trees, meta


def display(rows, meta):
    print(f"{OWNER} | {meta['source_table']} | {meta['source_url']}\nProcessed {meta['latest_data']} | "
          f"retrieved {meta['retrieved_at']} | {meta['warning']}")
    next_page = meta["next_offset"]
    if next_page is None:
        next_page = "window limit" if meta["window_limited"] else "end"
    print(f"{len(rows)} of {meta['total_count']} records | offset {meta['offset']} | next {next_page}")
    for item in meta["skipped"]:
        print("Skipped", item)
    for row in rows:
        r = {k: v if v is not None else "unknown" for k, v in row.items()}
        print(f"{r['tree_id']} | {r['unit']} | {r['address']}, {r['suburb']} | {r['common']} | {r['genus']} {r['species']}\n"
              f"  planted {r['plant_year']} | {r['age']} | health {r['health']} | structure {r['structure']} | {r['longitude']}, {r['latitude']}")
        if "objectid" in r:
            print(f"  removal record {r['objectid']} | edit year {r['edit_year']} | archive label {r['arch_descr']}")
        else:
            print(f"  height {r['height_range']}")


def feature(row):
    geo = None if row["longitude"] is None else {"type": "Point", "coordinates": [row["longitude"], row["latitude"]]}
    return {"type": "Feature", "properties": row, "geometry": geo}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or any(arg.split("=")[0] == "--format" for arg in argv)
    url = URL
    try:
        args = arguments(argv)
        url = BASE + (REMOVED if args.removed else INVENTORY)
        rows, meta = lookup(args, url)
    except (InvalidInput, FilterMismatch, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid tree data: "}
        message = prefix.get(code, "") + str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code

    if args.format == "geojson":
        print(json.dumps(geojson_envelope([feature(r) for r in rows], meta)))
    elif machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
