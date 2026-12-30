#!/usr/bin/env python3
"""Read recent Brisbane City Council recreational enterococci monitoring rounds."""
import argparse
import json
import re
from urllib.parse import parse_qs, urlencode, urlsplit
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch  # noqa: E402

HOST = "data.brisbane.qld.gov.au"
OWNER = "Brisbane City Council"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/waterway-health-recreational-enterococci-monitoring-results"
UNIT = "CFU per 100 mL"
SITES = 11
NOTICE = ("Historical samples only. NT means not tested. No current water quality, safety assessment or forecast. "
          "Individual results do not establish compliance with recreational water guidelines.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fetch_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested source or query")
    return json.loads(body.decode("utf-8"))


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--rounds", type=int, default=2, help="number of latest reporting dates (1–6)")
    p.add_argument("--site", help="site number, name or unambiguous location phrase")
    add_spatial_arguments(p)
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not 1 <= args.rounds <= 6 or args.site is not None and not any(c.isalnum() for c in plain(args.site)):
        p.error("expected 1–6 rounds and a nonempty site name")
    return args


def field(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("invalid monitoring record")
    return value.strip()


def sample_date(value):
    stamp = field(value)
    if date.fromisoformat(stamp).isoformat() != stamp:
        raise ValueError("invalid sample date")
    return stamp


def record(raw, require_point=False):
    number = raw["site_no"]
    if type(number) is not int or not 1 <= number <= SITES:
        raise ValueError("changed site identifiers")
    stamp = sample_date(raw["date"])
    label = field(raw["value"])
    if label == "NT":
        reading = None
    elif re.fullmatch("[0-9]+", label):
        reading = int(label)
    else:
        raise ValueError("unrecognised laboratory value or qualifier")
    point = raw.get("geolocation")
    lon = lat = None
    if point is None and require_point:
        raise ValueError("missing monitoring point")
    if point is not None:
        lon, lat = point["lon"], point["lat"]
        if (type(lon) not in (int, float) or type(lat) not in (int, float)
                or not -180 <= lon <= 180 or not -90 <= lat <= 90):
            raise ValueError("invalid monitoring point")
    return dict(longitude=lon, latitude=lat, site_no=number, site=field(raw["site_name"]),
                location=field(raw["location_description"]), date=stamp, source_value=label,
                tested=reading is not None, enterococci_cfu_per_100_ml=reading)


def select_site(sites, text, skipped):
    term = plain(text)
    matches = {n for n, name, _ in sites if term in (plain(name), str(n))}
    if not matches:
        # Match whole words so a short fragment cannot select the wrong site.
        phrase = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)")
        matches = {n for n, name, location in sites
                   if phrase.search(plain(name)) or phrase.search(plain(location))}
        if len({n for n, _, location in sites if location}) < SITES:
            raise ValueError(f"Cannot verify site. Skipped {len(skipped)}: {', '.join(skipped)}")
    if not matches and skipped:
        raise ValueError(f"Cannot verify site. Skipped {len(skipped)}: {', '.join(skipped)}")
    if len(matches) != 1:
        choices = dict.fromkeys(name for n, name, _ in sites if not matches or n in matches)
        reason = "ambiguous" if matches else "unknown"
        raise InvalidInput(f"{reason} site in recent rounds. Choose " + ", ".join(choices))
    return matches.pop()


def parse(data, args, today):
    size = SITES * args.rounds
    rows, total = data["results"], data["total_count"]
    if set(data) != {"total_count", "results"}:
        raise ValueError("Unrecognised council response")
    if type(total) is int and total == 0 and rows == []:
        return [], [], []
    if type(total) is not int or total < size or not isinstance(rows, list) or len(rows) != min(total, size + 1):
        raise ValueError("incomplete monitoring page")
    records, dates, skipped = [], [], []
    names, sites = {}, []
    require_point = args.bbox is not None or args.format == "geojson"
    for offset in range(0, size, SITES):
        group = rows[offset:offset + SITES]
        stamps = set()
        bad = []
        for number, raw in enumerate(group, 1):
            # Keep the round boundaries independent of laboratory value parsing.
            if isinstance(raw, dict):
                try:
                    stamps.add(sample_date(raw.get("date")))
                except ValueError:
                    pass
                site_no = raw.get("site_no")
                if type(site_no) is int and 1 <= site_no <= SITES and site_no != number:
                    raise ValueError("inconsistent site order")
                # Count possible site matches even when the lab value is unusable.
                name = raw.get("site_name")
                if isinstance(name, str) and name.strip() and "\ufffd" not in name:
                    name = name.strip()
                    if plain(names.setdefault(number, name)) != plain(name):
                        raise ValueError("inconsistent site names")
                    location = raw.get("location_description")
                    if not isinstance(location, str) or "\ufffd" in location:
                        location = ""
                    sites.append((number, name, location.strip()))
            try:
                item = record(raw, require_point)
            except (ValueError, KeyError, TypeError):
                label = raw.get("site_name") if isinstance(raw, dict) else None
                bad.append(label if isinstance(label, str) and label.strip() else f"site {number}")
                continue
            records.append(item)
        if len(stamps) != 1 or len(bad) == SITES:
            raise ValueError("incomplete or inconsistent sampling round")
        stamp = stamps.pop()
        dates.append(stamp)
        skipped.extend(f"{label} ({stamp})" for label in bad)
    if len({plain(name) for name in names.values()}) != len(names):
        raise ValueError("duplicate sites")
    if dates != sorted(set(dates), reverse=True) or len(rows) > size and sample_date(rows[size]["date"]) >= dates[-1]:
        raise ValueError("unexpected duplicate or out of order date")
    if date.fromisoformat(dates[0]) > today:
        raise ValueError("latest reporting round is in the future")
    if args.site:
        number = select_site(sites, args.site, skipped)
        records = [r for r in records if r["site_no"] == number]
        if not records:
            raise ValueError(f"Cannot verify site. Skipped {len(skipped)}: {', '.join(skipped)}")
    if args.bbox:
        west, south, east, north = args.bbox
        records = [r for r in records if west <= r["longitude"] <= east and south <= r["latitude"] <= north]
        if not records and skipped:
            raise ValueError(f"Cannot verify box. Skipped {len(skipped)}: {', '.join(skipped)}")
    return records, dates, skipped


def display(rows, meta):
    print(f"{OWNER} | {meta['source_url']}\nRetrieved {meta['retrieved_at']} | {meta['warning']}")
    print(f"Brisbane AEST | {len(rows)} verified matches in {len(meta['round_dates'])} latest rounds "
          f"| {meta['archive_rows']} archive rows")
    for row in rows:
        result = row["source_value"] + " " + UNIT if row["tested"] else "NT (not tested)"
        point = ("coordinates unavailable" if row["longitude"] is None
                 else f"lat {row['latitude']}, lon {row['longitude']}")
        print(f"{row['date']} | {row['site']} (site {row['site_no']}) | {result} | {row['location']} | {point}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    url = URL
    machine = "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv)
    try:
        args = arguments(argv)
        params = dict(select="site_no,site_name,date,value,location_description,geolocation",
                      order_by="date desc,site_no", limit=SITES * args.rounds + 1)
        url += "/records?" + urlencode(params)
        data = fetch_json(url, allowed_hosts=[HOST], timeout=16, max_bytes=200_000)
        today = datetime.now(timezone(timedelta(hours=10))).date()
        rows, dates, skipped = parse(data, args, today)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid monitoring data: "}
        message = prefix.get(code, "") + str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=dates[0] if dates else None)
    meta.update(archive_rows=data["total_count"], round_dates=dates, sites_per_round=SITES,
                total_count=len(rows), returned=len(rows), paging_finished=True, scope="requested recent rounds",
                unit=UNIT, timezone="Australia/Brisbane", warning=NOTICE,
                skipped_count=len(skipped), skipped=skipped)
    if skipped:
        meta["warning"] += f" Skipped {len(skipped)} invalid samples: {', '.join(skipped)}."
    if args.bbox:
        meta["bbox"] = args.bbox
    if not dates:
        meta["warning"] += " No samples listed. Water quality unknown."
    elif (today - date.fromisoformat(dates[0])).days > 60:
        meta["warning"] += " Stale samples. Latest round over 60 days old."
    if args.format == "geojson":
        features = [dict(type="Feature", properties=r,
                         geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]])) for r in rows]
        print(json.dumps(geojson_envelope(features, meta)))
    elif machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
