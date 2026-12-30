#!/usr/bin/env python3
"""Find Brisbane City Council pools, seasonal hours, facilities and access notes."""
import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import re
import unicodedata
import nzfetch  # noqa: E402

HOST = "data.brisbane.qld.gov.au"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/swimming-pools"
OWNER = "Brisbane City Council"
FIELDS = ("name", "address", "phone_no", "opening_hours", "facilities", "parking",
          "disability_access", "on_premise_disability_parking")
NOTICE = ("Seasonal listings only. Brisbane local AEST (UTC+10). Preserve all holiday and pool-specific "
          "notes. Current opening, access and availability unknown.")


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


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--search", help="text in pool name or address")
    p.add_argument("--facility", action="append", default=[],
                   help="text in the facilities description, repeat to require all")
    p.add_argument("--accessible", action="store_true", help="listed disability access")
    p.add_argument("--disability-parking", action="store_true", help="listed on-premise disability parking")
    p.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    p.add_argument("--format", choices=("json", "geojson"))
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    for value in (args.search, *args.facility):
        if value is not None and not plain(value):
            p.error("empty search text")
    return args


def record(row):
    item = {}
    for key in FIELDS:
        value = row.get(key)
        item[key] = value if isinstance(value, str) and value.strip() and "\ufffd" not in value else None
    if not item["name"]:
        raise ValueError("missing pool name")
    for flag in ("disability_access", "on_premise_disability_parking"):
        if item[flag] not in ("Yes", "No"):
            item[flag] = None
    lon, lat = row["geolocation"]["lon"], row["geolocation"]["lat"]
    if not (152 < lon < 154 and -28 < lat < -27):
        raise ValueError("invalid pool point")
    return dict(item, longitude=lon, latitude=lat)


def location(text):
    text = re.sub(r"\bmt\b\.?", "mount", plain(text))
    text = re.sub(r"\brd\b\.?", "road", text)
    return re.sub(r"\bst\b\.?", "street", text)


def facility(text):
    return re.sub(r"\b(\d+)\s*m(?:etres?|eters?)?\b", r"\1m", text)


def has_facility(term, description):
    literal = plain(term)
    term = facility(literal)
    # Apply boundaries only at measurement edges. Keep other text searchable by fragment.
    start = r"(?<![\d.])" if re.match(r"\d+(?:\.\d+)?m\b", term) else ""
    end = r"\b" if re.search(r"\d+m$", term) else ""
    if start or end:
        return re.search(start + re.escape(term) + end, facility(description)) is not None
    return literal in description or term in facility(description)


def matches(row, args):
    if args.search and not any(plain(args.search) in plain(row[key]) or
                               location(args.search) in location(row[key]) for key in ("name", "address")):
        return False
    description = plain(row["facilities"])
    if any(not has_facility(term, description) for term in args.facility):
        return False
    if args.accessible and row["disability_access"] != "Yes":
        return False
    if args.disability_parking and row["on_premise_disability_parking"] != "Yes":
        return False
    if args.bbox:
        w, s, e, n = args.bbox
        return w <= row["longitude"] <= e and s <= row["latitude"] <= n
    return True


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True,
                                         timeout=12, allowed_hosts=[HOST], max_bytes=500000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested source or query")
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict) and "metas" in data:
        if (data.get("dataset_id") != requested.path.rsplit("/", 1)[-1] or data.get("data_visible") is False
                or "error" in data or "errors" in data):
            raise ValueError("Unexpected council dataset metadata")
    return data


def lookup(args):
    metadata = fetch(URL)["metas"]
    count = metadata["default"]["records_count"]
    updated = date.fromisoformat(metadata["custom"]["last-updated-custom"])
    due = date.fromisoformat(metadata["custom"]["update-due-custom"])
    today = datetime.now(timezone(timedelta(hours=10))).date()
    if updated > today:
        raise ValueError("future dated council inventory")
    warning = NOTICE
    if today > due:
        warning = f"Council update overdue since {due}. Details may be outdated. " + NOTICE
    data = fetch(URL + "/records?limit=100&order_by=name")
    rows = data["results"]
    if set(data) != {"total_count", "results"}:
        raise ValueError("Unrecognised council response")
    if (type(count) is not int or not 0 <= count <= 100 or type(data["total_count"]) is not int or count != data["total_count"]
            or not isinstance(rows, list) or len(rows) != count):
        raise ValueError("incomplete or changing pool inventory")
    pools, skipped, unknown, seen = [], [], [], set()
    for index, row in enumerate(rows, 1):
        try:
            pool = record(row)
            if pool["name"] in seen:
                raise ValueError("duplicate pool name")
        except (ValueError, KeyError, TypeError, AttributeError):
            name = row.get("name") if isinstance(row, dict) else None
            skipped.append(name if isinstance(name, str) and name.strip() else f"row {index}")
            continue
        seen.add(pool["name"])
        missing = [key.replace("_", " ") for key in FIELDS if pool[key] is None]
        if missing:
            unknown.append(pool["name"] + " (" + ", ".join(missing) + ")")
        pools.append(pool)
    if count and not pools:
        raise ValueError("no readable pools")
    if skipped:
        warning += f" Skipped {len(skipped)} listings: " + ", ".join(skipped) + "."
    if unknown:
        warning += f" Fields unknown at {len(unknown)} pools: " + ", ".join(unknown) + "."
    pools = [r for r in pools if matches(r, args)]
    if not count:
        warning += " No pools listed. Facilities and access unknown."
    elif not pools:
        if skipped:
            raise ValueError("No verifiable match. " + warning)
        raise InvalidInput("no readable pools match, check spelling or broaden filters. " + warning)
    meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=updated.isoformat())
    meta.update(total_count=len(pools), inventory_count=count, paging_finished=True, warning=warning,
                partial=bool(skipped or unknown), skipped_count=len(skipped), skipped=skipped)
    if args.format == "geojson":
        pools = [dict(type="Feature", properties=r, geometry=dict(type="Point",
                 coordinates=[r["longitude"], r["latitude"]])) for r in pools]
    return pools, meta


def display(rows, meta):
    print(f"{OWNER} | {URL}\nRetrieved {meta['retrieved_at']} | updated {meta['latest_data']}\n{meta['warning']}")
    print(f"{len(rows)} matches in {meta['inventory_count']} listings")
    for r in rows:
        r = {key: value if value is not None else "unknown" for key, value in r.items()}
        print(f"\n{r['name']} | {r['address']} | {r['phone_no']} | {r['longitude']}, {r['latitude']} (lon, lat)")
        print(f"Disability access {r['disability_access']} | on-site disability parking "
              f"{r['on_premise_disability_parking']} | {r['parking']}")
        print("Facilities:", " ".join(r["facilities"].split()))
        print(r["opening_hours"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or any(arg.split("=")[0] == "--format" for arg in argv)
    try:
        args = arguments(argv)
        rows, meta = lookup(args)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid directory data: "}
        message = prefix.get(code, "") + str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    if args.format == "geojson":
        print(json.dumps(geojson_envelope(rows, meta)))
    elif machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
