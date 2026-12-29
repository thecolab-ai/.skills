#!/usr/bin/env python3
"""Read the latest Clean Energy Regulator NGER generation facility table."""
import html
import unicodedata
import argparse
from datetime import date, datetime
from html import unescape
import json
from urllib.parse import urlsplit
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

INDEX = "https://cer.gov.au/markets/reports-and-data/nger-reporting-data-and-registers"
SLUG = "/electricity-sector-emissions-and-generation-data-"
OWNER = "Clean Energy Regulator"
LICENCE = ("Filtered and reformatted. Based on Clean Energy Regulator material licensed under "
           "a Creative Commons Attribution 4.0 licence. https://cer.gov.au/about-us/our-policies/copyright")
STATES = ("ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA")
FIELDS = {
    "facility": "Facility name", "entity": "Reporting entity", "state": "State",
    "fuel": "Primary fuel", "grid": "Grid", "generation_mwh": "Electricity production (MWh)",
    "generation_gj": "Electricity production (GJ)", "grid_connected": "Grid connected",
    "scope1_t": "Total scope 1 emissions (t CO2-e)", "scope2_t": "Total scope 2 emissions (t CO2-e)",
    "total_t": "Total emissions (t CO2-e)", "intensity": "Emission intensity (t CO2-e/ MWh)",
    "note": "Important notes",
}
REQUIRED_COLUMNS = {label for key, label in FIELDS.items() if key not in ("generation_gj", "grid_connected")}
WARNING = ("Annual NGER facility rows may include aggregates or multiple reports of the same plant. "
           "Do not sum. Tonnes CO2-e. Intensity is rounded scope 1 per MWh of gross generation "
           "including own use. A reported intensity at zero production cannot establish a rate.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def check_url(url, final):
    target = urlsplit(final)
    paths = {urlsplit(url).path}
    # CER moved the index. Annual reports still use the original path.
    if url == INDEX:
        paths.add("/markets/reports-and-data/annual-nger-data-publication")
    if (target.scheme != "https" or target.netloc.lower() not in ("cer.gov.au", "cer.gov.au:443")
            or target.path.removesuffix("/") not in paths or target.query):
        raise ValueError("Redirect changed the CER resource")


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    check_url(url, final)
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def state_code(value):
    names = {"australian capital territory": "ACT", "new south wales": "NSW",
             "northern territory": "NT", "queensland": "QLD", "south australia": "SA",
             "tasmania": "TAS", "victoria": "VIC", "western australia": "WA"}
    key = plain(value)
    return names.get(key, key.upper())


def today():
    return datetime.now(ZoneInfo("Australia/Sydney")).date()


def fetch(url):
    page = fetch_text(url, timeout=15, allowed_hosts={"cer.gov.au"}, max_bytes=3_000_000)
    if not page.rstrip().endswith("</html>") or "\ufffd" in page or re.search(r'rel=["\x27]next', page, re.I):
        raise ValueError("Incomplete or paginated CER page")
    return page


def latest(page, current):
    years = re.findall(r'href="[^"]*' + SLUG + r'(20\d\d)-(\d\d)"', page)
    if not years:
        raise ValueError("No annual electricity publications")
    first, last = max(years)
    end = int(first) + 1
    # CER publishes the financial year ending June by the following 28 February.
    due = current.year - (1 if current > date(current.year, 2, 28) else 2)
    if end % 100 != int(last) or date(end, 6, 30) >= current:
        raise ValueError(f"Unexpected NGER financial year {first}-{last}")
    return INDEX + SLUG + first + "-" + last, first + "–" + last, end, end < due


def clean(value):
    if isinstance(value, str) and value.strip() not in ("", "-"):
        return value.strip()
    return None


def facility(row):
    rec = {key: clean(row.get(label)) for key, label in FIELDS.items()}
    for key in ("generation_mwh", "generation_gj", "scope1_t", "scope2_t", "total_t"):
        value = rec[key] or ""
        rec[key] = (int(value.replace(",", "")) if
                    re.fullmatch(r"[0-9]{1,15}|[0-9]{1,3}(?:,[0-9]{3}){1,4}", value) else None)
    if not re.fullmatch(r"[0-9]+\.[0-9]{2}", rec["intensity"] or ""):
        rec["intensity"] = None
    if rec["grid_connected"] not in ("On", "Off"):
        rec["grid_connected"] = None
    if rec["state"] not in STATES:
        rec["state"] = None
    rec["unknown"] = [key for key, value in rec.items() if value is None and key != "note"]
    return rec


def check_empty_csv(page, slug):
    # Even fully quoted, the published CSV header fits in half a KiB.
    # A larger download contradicts an empty embedded table.
    pattern = (r"""<a\b[^>]*\shref\s*=\s*["'](?:https://cer\.gov\.au)?/document/"""
               + re.escape(slug) + r"""(?:-\d+)?/?["'][^>]*>(.*?)</a>""")
    for label in re.findall(pattern, page, re.I | re.S):
        size = re.search(r"([0-9.]+)\s+KB CSV", label, re.I)
        if size and float(size[1]) > 0.5:
            raise ValueError("Empty table conflicts with advertised CSV size")


def parse(page, period, end, current):
    page = visible_html(page)
    stamp, = re.findall(r"<h2>Designated generation facility data " + period +
                        r"</h2>\s*<p>Information as at ([^<]+)\.</p>", page)
    issued = datetime.strptime(stamp, "%d %B %Y").date()
    if not date(end, 6, 30) < issued <= current:
        raise ValueError("Unexpected NGER table publication date")
    raw, = re.findall(r'<data-vis-wrapper\s+raw-data="([^"]+)"', page)
    rows = json.loads(unescape(raw))
    if not isinstance(rows, list):
        raise ValueError("Missing embedded table")
    if not rows:
        slug = "greenhouse-and-energy-information-designated-generation-facility-" + period.replace("–", "-")
        check_empty_csv(page, slug)
    records, skipped, columns = [], [], set()
    for i, item in enumerate(rows, 1):
        row = {" ".join(k.split()): v for k, v in item.items()} if isinstance(item, dict) else {}
        columns.update(row)
        if row.get("Type") == "C":
            continue
        if row.get("Type") != "F" or not clean(row.get("Facility name")):
            skipped.append(dict(row=i, name=clean(row.get("Facility name")), entity=clean(row.get("Reporting entity"))))
            continue
        records.append(facility(row))
    if rows and (not records or not REQUIRED_COLUMNS <= columns):
        raise ValueError("Missing facilities or changed NGER columns")
    return issued.isoformat(), records, skipped, len(rows)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--facility", help="Part of the published facility name")
    parser.add_argument("--entity", help="Part of the reporting entity name")
    parser.add_argument("--fuel", help="Exact primary fuel label")
    parser.add_argument("--grid", help="Exact grid label, including Off-grid")
    parser.add_argument("--state", type=state_code, choices=STATES)
    parser.add_argument("--json", action="store_true")
    url = INDEX

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(url, OWNER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-power-station-emissions: {message} ({url})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        filters = {key: plain(value) for key, value in vars(args).items()
                   if key in ("facility", "entity", "fuel", "grid", "state") and value is not None}
        if not all(filters.values()):
            raise Invalid("Supply non-empty filters")
        current = today()
        url, period, end, old = latest(fetch(INDEX), current)
        issued, records, skipped, count = parse(fetch(url), period, end, current)
        matches = []
        for record in records:
            missing = []
            for key, term in filters.items():
                value = plain(record[key])
                if not value:
                    missing.append(key)
                elif key in ("facility", "entity"):
                    if term not in value:
                        break
                elif term != value:
                    break
            else:
                if missing:
                    skipped.append(dict(name=record["facility"], entity=record["entity"],
                                        reason="unknown " + ", ".join(missing)))
                else:
                    matches.append(record)
        if not matches and skipped:
            raise ValueError("Skipped facilities could match")
        if records and not matches:
            raise Invalid(f"No matching verified facility for {period}. Values unknown. Skipped {len(skipped)}.")
    except Invalid as exc:
        return fail(2, str(exc))
    except ZoneInfoNotFoundError:
        return fail(3, "Missing Australia/Sydney time zone data")
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError, RecursionError) as exc:
        return fail(6, f"Cannot verify CER report: {exc}")

    meta = provenance(url, OWNER, licence=LICENCE, latest_data=issued)
    meta.update(financial_year=period, table_rows=count, total=len(records), returned=len(matches),
                paging_complete=True, partial=bool(skipped or any(r["unknown"] for r in matches)),
                skipped=len(skipped), skipped_rows=skipped, emissions_unit="t CO2-e",
                intensity_unit="t CO2-e/MWh", warning=WARNING + (" Stale report. A newer financial year is due." if old else ""))
    if not records:
        meta["warning"] += " No facilities listed in the embedded table. Emissions unknown."
    if args.json:
        print(json.dumps(result_envelope(matches, meta), ensure_ascii=False))
    else:
        print(f"CER {period} as at {issued} | {len(matches)} of {len(records)} facility reports")
        print(meta["warning"])
        if meta["partial"]:
            print("Partial results | skipped", len(skipped), skipped)
        for rec in matches:
            values = {k: v if v is not None else "unknown" for k, v in rec.items()}
            print("{facility} | {entity} | {state} | {fuel} | {grid} | grid connected: {grid_connected}".format(**values))
            print("  {generation_mwh} MWh | {generation_gj} GJ | scope 1 {scope1_t} t | scope 2 {scope2_t} t | "
                  "total {total_t} t | intensity {intensity} t CO2-e/MWh".format(**values))
            if rec["note"]:
                print(" ", rec["note"])
        print(LICENCE)
        print(f"Retrieved {meta['retrieved_at']} from {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
