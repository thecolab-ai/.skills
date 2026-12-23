#!/usr/bin/env python3
"""Read the public MyFuel NT All NT map and filter its current fuel listings locally."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://myfuelnt.nt.gov.au/Home/Results?Location=-19.23,133.21&FuelCode=ALL&Zoom=5"
OWNER = "Northern Territory Government (MyFuel NT)"
CODES = ("DL", "U91", "P95", "E10", "P98", "PD", "LPG", "B20", "E85", "LAF")
NOTE = ("Current map fields only, in Australian cents per litre. Price dates and actual stock unknown. "
        "Unavailable prices withheld. No scheduled prices. Map coverage may be partial.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing or invalid outlet text")
    return value.strip()


def parse_fuel(item, outlet_id, labels):
    code = text(item["FuelCode"])
    listed = item["isAvailable"]
    price = item["Price"]
    if item["OutletId"] != outlet_id or code not in labels or type(listed) is not bool:
        raise ValueError("Changed fuel identity or availability")
    if listed and price is not None and (type(price) not in (int, float)
                                         or not 0 < price < 10000 or round(price, 1) != price):
        raise ValueError("Unexpected listed fuel price")
    return dict(code=code, fuel=labels[code], listed_available=listed,
                price_cents_per_litre=price if listed else None)


def parse(page):
    # This is the data used to paint the markers, before client-side filtering.
    payloads = re.findall(r'<input [^>]*id="serverJson" value="([^"]+)"', page)
    if len(payloads) != 1 or "</html>" not in page:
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
    stations = data["FuelOutlet"]
    if not isinstance(stations, list):
        raise ValueError("Missing fuel outlets")
    seen, regions, rows = set(), set(), []
    for station in stations:
        uid = station["FuelOutletId"]
        region = station["RegionId"]
        postcode = text(station["Postcode"])
        if (type(uid) is not int or uid <= 0 or uid in seen or type(region) is not int
                or station["IsActive"] is not True or station["OutletState"] != "NT"
                or not re.fullmatch(r"[0-9]{4}", postcode) or not isinstance(station["AvailableFuels"], list)):
            raise ValueError("Duplicate or unexpected NT outlet")
        fuels = [parse_fuel(f, uid, labels) for f in station["AvailableFuels"]]
        if len({f["code"] for f in fuels}) != len(fuels):
            raise ValueError("Repeated fuel at outlet")
        rows.append(dict(outlet=text(station["OutletName"]), address=text(station["Address"]),
                         suburb=text(station["Suburb"]), postcode=postcode, fuels=fuels))
        seen.add(uid)
        regions.add(region)
    if regions != set(range(1, 10)) or not any(r["fuels"] for r in rows):
        raise ValueError("Incomplete All NT coverage or empty fuel list")
    return rows


def select(rows, args):
    results = []
    for row in rows:
        if args.suburb and args.suburb.strip().casefold() != row["suburb"].casefold():
            continue
        if args.postcode and args.postcode != row["postcode"]:
            continue
        if args.outlet and args.outlet.strip().casefold() not in row["outlet"].casefold():
            continue
        if args.fuel:
            fuels = [f for f in row["fuels"] if f["code"] == args.fuel]
            if not fuels:
                continue
            row = dict(row, fuels=fuels)
        results.append(row)
    if not results:
        raise InputError("No matching map entries. Check the locality and fuel code. Stock is unknown.")
    return results


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--suburb", help="exact suburb, case-insensitive")
    parser.add_argument("--postcode", help="four digits including leading zeroes")
    parser.add_argument("--outlet", help="part of an outlet name")
    parser.add_argument("--fuel", type=str.upper, choices=CODES, help="exact fuel code")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.postcode is not None and not re.fullmatch(r"[0-9]{4}", args.postcode):
            raise InputError("Use a four-digit postcode")
        if any(x is not None and not x.strip() for x in (args.suburb, args.outlet)):
            raise InputError("Suburb and outlet names must not be blank")
        page = nzfetch.fetch_text(URL, allowed_hosts={"myfuelnt.nt.gov.au"}, timeout=16, max_bytes=2000000)
        rows = parse(page)
        results = select(rows, args)
        meta = provenance(URL, OWNER)
        meta.update(map_outlets=len(rows), returned_outlets=len(results), map_fuels=sum(len(r["fuels"]) for r in rows),
                    returned_fuels=sum(len(r["fuels"]) for r in results), price_date=None,
                    paging_complete=True, scope="embedded All NT map", note=NOTE)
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
        print(NOTE)
        for row in results:
            print(f"\n{row['outlet']} · {row['address']}, {row['suburb']} {row['postcode']}")
            if not row["fuels"]:
                print("  No fuel details listed")
            for f in row["fuels"]:
                price = f["price_cents_per_litre"]
                label = "listed available" if f["listed_available"] else "listed unavailable"
                value = f"{price:.1f} c/L" if price is not None else "price unknown"
                print(f"  {f['fuel']} ({f['code']}) · {label} · {value}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
