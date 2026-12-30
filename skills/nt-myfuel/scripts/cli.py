#!/usr/bin/env python3
"""Read the public MyFuel NT All NT map and filter its current fuel listings locally."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://myfuelnt.nt.gov.au/Home/Results?Location=-19.23,133.21&FuelCode=ALL&Zoom=5"
OWNER = "Northern Territory Government (MyFuel NT)"
CODES = {
    "DL": "Diesel", "U91": "Unleaded 91", "P95": "Premium 95", "E10": "Ethanol 94 (E10)",
    "P98": "Premium 98", "PD": "Premium Diesel", "LPG": "LPG", "B20": "Biodiesel 20",
    "E85": "Ethanol 105 (E85)", "LAF": "Low Aromatic Fuel",
}
NOTE = ("Current map fields only, in Australian cents per litre. Price dates and actual stock unknown. "
        "Unavailable prices withheld. No scheduled prices. Map coverage may be partial.")


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    # Compare decoded pairs including repeats, allowing reordered or re-encoded parameters.
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(expected.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Redirect changed the source or request parameters")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing or invalid outlet text")
    return value.strip()


def fuel_code(value):
    query = plain(value)
    for code, name in CODES.items():
        if query in (plain(code), plain(name)):
            return code
    return value


def parse_fuel(item, outlet_id, labels):
    code = text(item["FuelCode"])
    listed = item.get("isAvailable")
    if type(listed) is not bool:
        listed = None
    price = item.get("Price")
    if type(item["OutletId"]) is not int or item["OutletId"] != outlet_id or code not in labels:
        raise ValueError("Changed fuel identity or availability")
    if listed and price is not None and (type(price) not in (int, float)
                                         or not 0 < price < 10000 or round(price, 2) != price):
        price = None
    fuel = dict(code=code, fuel=labels[code], listed_available=listed,
                price_cents_per_litre=price if listed else None)
    if listed is False:
        for key, field in (("UnavailableCode", "unavailable_reason"), ("UnavailableEta", "unavailable_eta")):
            value = item.get(key)
            if isinstance(value, str) and value.strip() and value.isprintable():
                fuel[field] = value.strip()
    return fuel


def parse(page, named_grade=None):
    # This is the data used to paint the markers, before client-side filtering.
    payloads = re.findall(r'<input [^>]*id="serverJson" value="([^"]+)"', page)
    if (len(payloads) != 1 or "</html>" not in page
            or re.search(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?next(?=\s|["'])|next(?=[\s/>]))""", page, re.I)):
        raise ValueError("Missing or incomplete MyFuel NT map")
    data = json.loads(html.unescape(payloads[0]))
    if (data["Location"] != "-19.23,133.21" or data["Zoom"] != 5 or data["FuelCode"] != "ALL"
            or data["RegionId"] is not None or data["BrandIdentifier"] != "" or data["Suburb"] != ""):
        raise ValueError("The response is not the All NT map")
    labels = {}
    for option in data["FuelTypeList"]:
        code = option["Value"]
        if code not in ("ALL", "ALLD", "ALLU"):
            if code in labels:
                raise ValueError("Repeated fuel type")
            labels[code] = text(option["Text"])
    if set(labels) != set(CODES):
        raise ValueError("Changed fuel code list")
    for code, label in labels.items():
        known = fuel_code(label)
        if known in CODES and known != code:
            raise ValueError("Conflicting MyFuel NT fuel code and grade label")
    if named_grade and plain(labels[named_grade]) != plain(CODES[named_grade]):
        raise ValueError("Changed MyFuel NT grade label. Check the current map before selecting a fuel.")
    stations = data["FuelOutlet"]
    if not isinstance(stations, list):
        raise ValueError("Missing fuel outlets")
    regions, rows, skipped = set(), [], []
    inactive = 0
    missing_region = False
    ids = Counter(s["FuelOutletId"] for s in stations if isinstance(s, dict)
                  and s.get("IsActive") is True and type(s.get("FuelOutletId")) is int)
    for number, station in enumerate(stations, 1):
        if not isinstance(station, dict):
            missing_region = True
            skipped.append(f"outlet row {number}")
            continue
        if type(station.get("RegionId")) is int:
            regions.add(station["RegionId"])
        if station.get("IsActive") is False:
            inactive += 1
            continue
        try:
            uid = station["FuelOutletId"]
            region = station["RegionId"]
            postcode = text(station["Postcode"])
            if (type(uid) is not int or uid <= 0 or ids[uid] != 1 or type(region) is not int
                    or station["IsActive"] is not True or station["OutletState"] not in ("NT", "WA", "SA", "QLD")
                    or not re.fullmatch(r"[0-9]{4}", postcode) or not isinstance(station["AvailableFuels"], list)):
                raise ValueError("Duplicate or unexpected NT outlet")
            name = text(station["OutletName"])
            address = text(station["Address"])
            suburb = text(station["Suburb"])
        except (ValueError, KeyError, TypeError):
            if type(station.get("RegionId")) is not int:
                missing_region = True
            skipped.append(f"outlet row {number} ({station.get('OutletName', '?')}, ID {station.get('FuelOutletId', '?')})")
            continue
        fuels = []
        entries = station["AvailableFuels"]
        codes = Counter(f["FuelCode"].strip() for f in entries
                        if isinstance(f, dict) and isinstance(f.get("FuelCode"), str))
        for pos, entry in enumerate(entries, 1):
            try:
                fuel = parse_fuel(entry, uid, labels)
                if codes[fuel["code"]] != 1:
                    raise ValueError("Repeated fuel")
                fuels.append(fuel)
            except (ValueError, KeyError, TypeError):
                code = entry.get("FuelCode", "?") if isinstance(entry, dict) else "?"
                skipped.append(f"{name} ({code}, entry {pos})")
        rows.append(dict(outlet=name, address=address, suburb=suburb, postcode=postcode,
                         state=station["OutletState"], fuels=fuels))
    expected = set(range(1, 10))
    if (regions - expected or len(expected - regions) > int(missing_region)
            or not any(r["fuels"] for r in rows)):
        raise ValueError("Incomplete All NT coverage or empty fuel list")
    return rows, inactive, skipped


def select(rows, args, warning, skipped):
    results = []
    for row in rows:
        if args.suburb and plain(args.suburb) != plain(row["suburb"]):
            continue
        if args.postcode and args.postcode != row["postcode"]:
            continue
        if args.outlet and plain(args.outlet) not in plain(row["outlet"]):
            continue
        if args.fuel:
            fuels = [f for f in row["fuels"] if f["code"] == args.fuel]
            if not fuels:
                continue
            row = dict(row, fuels=fuels)
        results.append(row)
    if not results and skipped:
        raise ValueError("No verified match in incomplete map. " + warning)
    if not results:
        raise InputError("No matching map entries. Check the locality and fuel code. Stock is unknown. " + warning)
    return results


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--suburb", help="exact suburb, case-insensitive")
    parser.add_argument("--postcode", help="four digits including leading zeroes")
    parser.add_argument("--outlet", help="part of an outlet name")
    parser.add_argument("--fuel", help="full grade name or exact code from " + ", ".join(CODES))
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        named_grade = None
        if args.fuel is not None:
            code = fuel_code(args.fuel)
            if code not in CODES:
                raise InputError("Use a full grade name or fuel code from " + ", ".join(CODES))
            if plain(args.fuel) != plain(code):
                named_grade = code
            args.fuel = code
        if args.postcode is not None and not re.fullmatch(r"[0-9]{4}", args.postcode):
            raise InputError("Use a four-digit postcode")
        if any(x is not None and not plain(x) for x in (args.suburb, args.outlet)):
            raise InputError("Suburb and outlet names must not be blank")
        page = fetch_text(URL, allowed_hosts={"myfuelnt.nt.gov.au"}, timeout=16, max_bytes=2000000)
        rows, inactive, skipped = parse(page, named_grade)
        unknown = [f"{r['outlet']} ({f['code']})" for r in rows for f in r["fuels"]
                   if f["listed_available"] and f["price_cents_per_litre"] is None]
        uncertain = [f"{r['outlet']} ({f['code']})" for r in rows for f in r["fuels"]
                     if f["listed_available"] is None]
        note = NOTE
        if skipped:
            note += f" Skipped {len(skipped)} unreadable records: " + ", ".join(skipped) + "."
        if uncertain:
            note += f" Availability and price unknown ({len(uncertain)}): " + ", ".join(uncertain) + "."
        if unknown:
            note += f" Listed available but price unknown ({len(unknown)}): " + ", ".join(unknown) + "."
        results = select(rows, args, note, skipped)
        if any(f.get("unavailable_eta") for row in results for f in row["fuels"]):
            note += " Published unavailability ETAs may be out of date. Resupply is unconfirmed."
        meta = provenance(URL, OWNER)
        meta.update(inactive_outlets=inactive, map_outlets=len(rows), returned_outlets=len(results), map_fuels=sum(len(r["fuels"]) for r in rows),
                    returned_fuels=sum(len(r["fuels"]) for r in results), price_date=None,
                    paging_complete=True, scope="embedded All NT map", note=note,
                    partial=bool(unknown or uncertain or skipped), skipped=skipped, skipped_count=len(skipped),
                    unknown_availability=len(uncertain),
                    unknown_prices=len(unknown))
        data = result_envelope(results, meta)
    except (ValueError, KeyError, TypeError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"MyFuel NT network error: {exc}"
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = str(exc) if code == 2 else f"Unexpected MyFuel NT data: {exc}"
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} · {URL} · retrieved {meta['retrieved_at']}")
        print(f"{len(results)} of {len(rows)} outlets · {meta['returned_fuels']} of {meta['map_fuels']} fuel entries")
        print(meta["note"])
        if inactive:
            print(f"Excluded {inactive} inactive outlets.")
        for row in results:
            print(f"\n{row['outlet']} · {row['address']}, {row['suburb']} {row['state']} {row['postcode']}")
            if not row["fuels"]:
                print("  No fuel details listed")
            for f in row["fuels"]:
                price = f["price_cents_per_litre"]
                label = "listed available" if f["listed_available"] else "listed unavailable"
                if f["listed_available"] is None:
                    label = "availability unknown"
                value = f"{price} c/L" if price is not None else "price unknown"
                if "unavailable_reason" in f:
                    label += " · " + f["unavailable_reason"]
                if "unavailable_eta" in f:
                    label += " · listed ETA " + f["unavailable_eta"]
                print(f"  {f['fuel']} ({f['code']}) · {label} · {value}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
