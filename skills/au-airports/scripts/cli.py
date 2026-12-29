#!/usr/bin/env python3
"""Find Australian airfields in the OurAirports community directory."""
import html
import unicodedata
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import re
import sys

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

INDEX = "https://ourairports.com/countries/AU/"
URL = INDEX + "airports.csv"
OWNER = "OurAirports"
STATES = ("ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA", "XX")
TYPES = {"small_airport", "medium_airport", "large_airport", "heliport", "closed", "seaplane_base"}
CODES = ("ident", "iata_code", "icao_code", "gps_code", "local_code")
HEADERS = ("id ident type name latitude_deg longitude_deg elevation_ft continent country_name iso_country "
           "region_name iso_region local_region municipality scheduled_service gps_code icao_code iata_code "
           "local_code home_link wikipedia_link keywords score last_updated").split()
NOTICE = ("Community data including closed sites. Records may be old. Current service and access unknown. "
          "Missing codes or elevation are unknown. Unsuitable for navigation or flight planning.")


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if final.rstrip("/") != url.rstrip("/"):
        raise ValueError("Redirect changed the requested page or query")
    return body.decode("utf-8", "replace")


def plain(text, *, dash=" "):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", dash, text).casefold().split())


def code_key(text):
    # Keep every separator in an exact identifier, including leading and trailing dashes.
    return plain(text, dash="-").upper()


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def airport(r, now):
    if None in r or None in r.values() or any("�" in v for v in r.values()) \
            or r["iso_country"] != "AU" or r["country_name"] != "Australia":
        raise ValueError("Missing or non-Australian record")
    state = r["local_region"]
    if (state not in STATES or r["iso_region"] != "AU-" + state or not r["region_name"].strip()
            or r["type"] not in TYPES or r["scheduled_service"] not in {"0", "1"}
            or not r["name"].strip() or not r["ident"]):
        raise ValueError("Invalid airport")
    if any(r[k] and not re.fullmatch(r"[A-Z0-9-]+", r[k]) for k in CODES):
        raise ValueError("Changed airport code format")
    point = [float(r["longitude_deg"]), float(r["latitude_deg"])]
    if not (110 <= point[0] <= 161 and -56 <= point[1] <= -9):
        raise ValueError("Invalid Australian map point")
    updated = datetime.fromisoformat(r["last_updated"])
    if updated.utcoffset() is None or updated > now:
        raise ValueError("Missing zone or future record date")
    return dict(name=r["name"], type=r["type"], state=state, region=r["region_name"],
                keywords=r["keywords"] or None, municipality=r["municipality"] or None, point=point,
                elevation_ft=int(r["elevation_ft"]) if r["elevation_ft"] else None,
                scheduled_service=r["scheduled_service"] == "1",
                last_updated=updated.astimezone(timezone.utc).isoformat(),
                **{k: r[k] or None for k in CODES})


def parse(page, text, now, skipped=None):
    page = visible_html(page)
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    if "</html>" not in page or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I):
        raise ValueError("Incomplete country page or CSV")
    count, = re.findall(r'<a href="/countries/AU/airports.html">\s*Airports\s*'
                        r'<span class="badge hidden-sm">([\d,]+)</span>', page)
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    if reader.fieldnames != HEADERS:
        raise ValueError("Changed airport columns")
    records = list(reader)
    if not re.fullmatch(r"0|[1-9]\d*|[1-9]\d{0,2}(?:,\d{3})+", count) or len(records) != int(count.replace(",", "")):
        raise ValueError("Airport export count mismatch with the Australian directory")
    if not records:
        if re.search(r"unavailable|unable to load|maintenance|access denied", page, re.I):
            raise ValueError("Unverified directory count")
        return []
    ids = Counter(r["ident"] for r in records)
    if skipped is None:
        skipped = []
    results = []
    for pos, r in enumerate(records, 1):
        try:
            if ids[r["ident"]] > 1:
                raise ValueError("duplicate identifier")
            results.append(airport(r, now))
        except (ValueError, OverflowError):
            ident = r["ident"] or "unknown identifier"
            skipped.append(f"row {pos} ({ident})")
    if not results:
        raise ValueError(f"No verifiable airports. Skipped {len(skipped)} rows.")
    return results


def matches(row, args):
    if args.code and not any(args.code == row[key] for key in CODES):
        return False
    if args.name and not any(args.name in plain(value) for value in
                             (row["name"], row["municipality"], row["keywords"])):
        return False
    if args.state and row["state"] != args.state:
        return False
    if args.scheduled and not row["scheduled_service"]:
        return False
    if args.bbox:
        w, s, e, n = args.bbox
        x, y = row["point"]
        return w <= x <= e and s <= y <= n
    return True


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    add_spatial_arguments(parser)
    parser.add_argument("--code", type=code_key, help="exact identifier, IATA, ICAO, GPS or local code")
    parser.add_argument("--name", type=plain, help="part of airport name, served municipality or directory keywords")
    parser.add_argument("--state", type=str.upper, choices=STATES)
    parser.add_argument("--scheduled", action="store_true", help="only rows flagged for scheduled airline service")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 200 or args.code == "" or args.name == "":
        raise Invalid("Supply nonblank filters and a limit of 1–200")
    if not any((args.code, args.name, args.state, args.bbox, args.scheduled)):
        raise Invalid("Supply at least one airport filter")
    opts = dict(allowed_hosts={"ourairports.com"}, timeout=12)
    page = fetch_text(INDEX, max_bytes=500_000, **opts)
    text = fetch_text(URL, max_bytes=2_000_000, **opts)
    now = datetime.now(timezone.utc)
    skipped = []
    records = parse(page, text, now, skipped)
    selected = [r for r in records if matches(r, args)]
    warning = NOTICE
    if skipped:
        warning += f" Partial directory. Skipped {len(skipped)} invalid or duplicate entries: {', '.join(skipped)}."
        if not selected:
            raise ValueError(warning + " Cannot verify a match.")
    if not records:
        warning += " No airports listed in the export. Directory coverage and service unknown."
    elif not selected:
        raise Invalid("No matching Australian directory entries. Coverage unknown.")
    rows = selected[:args.limit]
    meta = provenance(URL, OWNER, licence="Public Domain", retrieved_at=now.isoformat(),
                      latest_data=max((r["last_updated"] for r in records), default=None))
    meta.update(total=len(selected), returned=len(rows), truncated=len(rows) < len(selected), paging_complete=True,
                country_rows=len(records) + len(skipped), directory_url=INDEX, warning=warning,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", properties=r,
                                      geometry=dict(type="Point", coordinates=r.pop("point"))) for r in rows], meta)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        data = run(argv)
    except (ValueError, csv.Error, OverflowError, nzfetch.FetchError) as exc:
        code, message = 6, f"Cannot verify directory: {exc}"
        if isinstance(exc, Invalid):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if any(v in ("--json", "--format") or v.startswith("--format=") for v in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']} | newest record {meta.get('latest_data') or 'unknown'}")
        print(f"{meta['returned']} of {meta['total']} matches across {meta['country_rows']} entries. {meta['warning']}")
        for r in data["results"]:
            print(r["name"], r["type"], r["region"], r["municipality"] or "municipality unknown", sep=" | ")
            print("  " + " | ".join(f"{k} {r[k] or '–'}" for k in CODES))
            if r["keywords"]:
                print("  Directory keywords:", r["keywords"])
            elevation = r["elevation_ft"]
            print(f"  lon,lat {r['point']} | elevation {elevation if elevation is not None else 'unknown'} ft MSL"
                  f" | scheduled flag {r['scheduled_service']} | updated {r['last_updated']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
