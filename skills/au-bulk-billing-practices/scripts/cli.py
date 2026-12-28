#!/usr/bin/env python3
"""Read listings from the Australian Government bulk billing practice finder."""
import argparse
import html
import unicodedata
import json
from pathlib import Path
import re
import sys

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://healthgovau.github.io/public-data/healthdirect/gp-bb-finder.json"
PAGE = "https://www.health.gov.au/bulk-billing"
OWNER = "Department of Health, Disability and Ageing"
LICENCE = "© Commonwealth of Australia. Personal or internal use only. Third-party rights may apply."
MIN_ROWS = 3000
STATES = {"ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA"}
NOTE = ("Undated bulk billing map listings. Freshness and completeness unknown. A listing cannot confirm "
        "incentive program participation, billing for a service or patient, fees or availability. "
        "Rows can repeat or lack a name.")


def plain(text, *, keep_commas=False):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    if not keep_commas:
        text = text.replace(",", " ")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def contact(entry):
    phone = entry.get("phone")
    website = entry.get("url")
    # Some entries supply bare domains. Preserve the published spelling, never follow them.
    if (not isinstance(phone, str) or not re.fullmatch(r"\+?[()0-9 -]+", phone)
            or len(re.sub(r"\D", "", phone)) < 6):
        phone = None
    if not isinstance(website, str) or not re.fullmatch(
            r"(?:https?://)?(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}(?:[/?#][^\s<>]*)?",
            website.strip(), re.I):
        website = None
    return phone, website.strip() if website else None


def practice(entry):
    if not isinstance(entry, dict):
        raise ValueError("Invalid feature")
    name, address, state = entry.get("name"), entry.get("address"), entry.get("state")
    if name is not None and (not isinstance(name, str) or not name.strip()):
        raise ValueError("Invalid name")
    match = isinstance(address, str) and re.fullmatch(r".+ ([A-Z]{2,3}) ([0-9]{4})", address.strip())
    if not match or match[1] != state or state not in STATES:
        raise ValueError("Missing or inconsistent physical address")
    lon, lat = entry.get("lng"), entry.get("lat")
    if not (isinstance(lon, (float, int)) and isinstance(lat, (float, int))
            and 100 < lon < 170 and -45 < lat < -8):
        raise ValueError("Unrecognised location")
    phone, website = contact(entry)
    return dict(practice=name, address=address, state=state, postcode=match[2],
                longitude=lon, latitude=lat, phone=phone, website=website)


def parse(data):
    if not isinstance(data, dict) or set(data) != {"features"} or not isinstance(data["features"], list):
        raise ValueError("Unexpected or paged file")
    rows, skipped = [], []
    for index, entry in enumerate(data["features"], 1):
        try:
            rows.append(practice(entry))
        except ValueError as exc:
            fields = entry if isinstance(entry, dict) else {}
            label = next((fields[k] for k in ("name", "address") if isinstance(fields.get(k), str)
                          and fields[k].strip()), "unnamed")
            skipped.append(f"#{index} {label} ({exc})")
    if not any(row["practice"] for row in rows):
        raise ValueError("Practice names unavailable")
    if len(data["features"]) < MIN_ROWS or {row["state"] for row in rows} != STATES:
        raise ValueError("Unexpected directory size or missing jurisdictions")
    return rows, skipped


def matches(row, args, term, *, keep_commas=False):
    if args.postcode and row["postcode"] != args.postcode:
        return False
    if term and not any(term in plain(row[field], keep_commas=keep_commas)
                        for field in ("practice", "address")):
        return False
    if args.bbox:
        w, s, e, n = args.bbox
        return w <= row["longitude"] <= e and s <= row["latitude"] <= n
    return True


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="Part of the practice name or address")
    parser.add_argument("--postcode", help="Exact four-digit postcode")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)

    def meta():
        return provenance(URL, OWNER, licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        literal = plain(args.query, keep_commas=True)
        if args.query is not None and not literal:
            raise Invalid("Blank practice or address query")
        if args.postcode is not None and not re.fullmatch("[0-9]{4}", args.postcode):
            raise Invalid("Use four postcode digits")
        if not (args.query or args.postcode or args.bbox):
            raise Invalid("Supply text, --postcode or --bbox")
        if not 1 <= args.limit <= 100:
            raise Invalid("Limit must be from 1 to 100")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=["healthgovau.github.io"], timeout=15,
                                             max_bytes=3_000_000, expect_json=True, accept="application/json,*/*")
        if final != URL:
            raise ValueError("Unexpected map redirect")
        rows, skipped = parse(json.loads(body.decode("utf-8")))
        # Preserve comma-specific matches before a broader search can displace them at the limit.
        found = []
        if "," in literal:
            found = [r for r in rows if matches(r, args, literal, keep_commas=True)]
        term = plain(args.query)
        if not found and (term or args.query is None):
            found = [r for r in rows if matches(r, args, term)]
        kept = found[:args.limit]
        info = meta()
        info.update(source_page=PAGE, latest_data=None, listed=len(rows), matched=len(found),
                    returned=len(kept), paging_complete=True, truncated=len(kept) < len(found),
                    unnamed_listings=sum(r["practice"] is None for r in rows), warning=NOTE)
        if skipped:
            info.update(partial=True, skipped_count=len(skipped), skipped=skipped)
            info["warning"] += f" Skipped {len(skipped)} listings: " + ", ".join(skipped)
            if not found:
                return error_envelope(6, "Cannot verify a match. " + info["warning"], info)
        if not found:
            return error_envelope(2, "No matching map listing. Billing and practice availability unknown.", info)
        if args.format == "geojson":
            return geojson_envelope([dict(type="Feature", properties=r,
                                          geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                                     for r in kept], info)
        return result_envelope(kept, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify GP map: {exc}", meta())


def main(argv):
    result = run(argv)
    meta = result["meta"]
    if any(v in ("--json", "--format") or v.startswith("--format=") for v in argv):
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], PAGE, file=sys.stderr)
    else:
        print(OWNER, PAGE, "retrieved", meta["retrieved_at"])
        print(LICENCE)
        print(meta["warning"])
        print(meta["returned"], "of", meta["matched"], "matching listings")
        for r in result["results"]:
            print(r["practice"] or "Name unknown", r["address"],
                  r["phone"] or "Phone unknown", r["website"] or "Website unknown", sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
