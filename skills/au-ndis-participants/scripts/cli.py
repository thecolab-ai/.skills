#!/usr/bin/env python3
"""Find active NDIS participant counts by Australian area and quarter end."""
import argparse
import csv
from datetime import datetime
import html
import io
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "dataresearch.ndis.gov.au"
ROOT = f"https://{HOST}"
PAGE = ROOT + "/datasets/participant-datasets"
OWNER = "National Disability Insurance Agency"
TERMS = "© National Disability Insurance Scheme Agency 2013. CC BY 4.0 with exclusions. Commercial links require permission."
NOTE = ("Active participants by residence. Small counts and related data are modified for privacy. "
        "Other can include small areas or missing locations. Do not sum rows or infer zeros.")
FIELDS = {
    "lga": ["ReportDt", "StateCd", "RsdsInSrvcDstrctNm", "LGANm2020", "PrtcpntCnt"],
    "sa2": ["RprtDt", "StateCd", "SA2Cd2016", "SA2Nm2016", "PrtcpntCnt"],
}
STATES = "ACT NSW NT QLD SA TAS VIC WA".split()
STATE_NAMES = {
    "australian capital territory": "ACT", "new south wales": "NSW", "northern territory": "NT",
    "queensland": "QLD", "south australia": "SA", "tasmania": "TAS", "victoria": "VIC",
    "western australia": "WA",
}


def request_key(url):
    parts = urlsplit(url)
    query = sorted(parse_qsl(parts.query, keep_blank_values=True, errors="strict"))
    return parts.scheme, parts.netloc, parts.path.removesuffix("/"), query


def state_code(text):
    key = plain(text)
    return STATE_NAMES.get(key, key.upper())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def resolve(page, kind, today):
    label = "Participants by " + kind.upper() + " data"
    pattern = (r"Data current as at:\s*(\d+ \w+ \d{4})</p><ul><li>"
               r'<a href="(/media/\d+/download\?attachment)"[^>]*>'
               + label + r"\s*\(CSV (\d+(?:\.\d+)?)(KB|MB)\)</a>")
    (stamp, path, size, unit), = re.findall(pattern, html.unescape(page))
    latest = datetime.strptime(stamp, "%d %B %Y").date()
    if latest > today:
        raise ValueError("Quarter is in the future")
    return ROOT + path, latest, float(size) * (1024 if unit == "KB" else 1024**2)


def read_rows(raw, kind, skipped=None, jurisdictions=None):
    if skipped is None:
        skipped = []
    if jurisdictions is None:
        jurisdictions = {}
    if not raw.endswith(b"\n"):
        raise ValueError("Incomplete CSV")
    lines = io.StringIO(raw.decode("utf-8-sig"))
    if next(csv.reader(lines, strict=True), None) != FIELDS[kind]:
        raise ValueError("Unexpected columns")
    dates = {}
    rows = {}
    conflicts = set()
    for number, line in enumerate(lines, 2):
        values = []
        try:
            values = next(csv.reader([line], strict=True))
            stamp, state = values[:2]
            if stamp not in dates:
                if not re.fullmatch(r"(31MAR|30JUN|30SEP|31DEC)[0-9]{4}", stamp):
                    raise ValueError
                dates[stamp] = datetime.strptime(stamp, "%d%b%Y").date().isoformat()
            if state not in STATES + ["OT", "MIS"]:
                raise ValueError
            # A damaged count is still evidence that the jurisdiction was present.
            jurisdictions.setdefault(dates[stamp], set()).add(state)
            _, _, detail, name, count = values
            if not all(v.strip() and all(c.isprintable() or unicodedata.category(c) == "Zs" for c in v)
                       for v in (detail, name)):
                raise ValueError
            if not re.fullmatch(r"<11|[1-9][0-9]*", count):
                raise ValueError
            if kind == "sa2" and not re.fullmatch(r"[0-9]{9}|Other|-", detail):
                raise ValueError
        except (ValueError, csv.Error):
            skipped.append(f"row {number} ({' / '.join(values[:4])})")
            continue
        # A numeric SA2 identifies the area within a state and quarter. Keep
        # district/name pairs for LGAs and names for non-specific SA2 codes.
        key = tuple(values[:3] if kind == "sa2" and detail.isdigit() else values[:4])
        if key in rows:
            skipped.append(f"row {number} (duplicate {' / '.join(values[:4])})")
            if rows[key]["participants"] != count or rows[key]["area"] != name:
                conflicts.add(key)
            continue
        row = dict(quarter_end=dates[stamp], state=state, area=name, participants=count)
        row["service_district" if kind == "lga" else "sa2_code"] = detail
        rows[key] = row
    for key in sorted(conflicts):
        skipped.append("conflicting " + " / ".join(key))
        del rows[key]
    if not rows:
        raise ValueError("Missing participant records")
    return list(rows.values())


def read(url, **opts):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], **opts)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the requested resource or parameters")
    return raw


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", choices=FIELDS)
    parser.add_argument("area", nargs="?", help="Area name fragment or exact SA2 code")
    parser.add_argument("--district", help="Exact LGA service district, optionally combined with an area")
    parser.add_argument("--state", type=state_code, choices=STATES + ["OT", "MIS"])
    parser.add_argument("--quarter", help="Exact quarter end YYYY-MM-DD, defaults to latest release")
    parser.add_argument("--json", action="store_true")
    url = PAGE

    def meta():
        return provenance(url, OWNER, licence=TERMS)

    try:
        args = parser.parse_intermixed_args(argv)
        term = plain(args.area)
        district = plain(args.district)
        if args.district is not None and (args.kind != "lga" or not district):
            raise Invalid("Supply a nonblank service district for lga only")
        if not term and (args.area is not None or not district):
            raise Invalid("Supply an area or use lga with --district")
        if args.quarter is not None and not re.fullmatch(r"\d{4}-(03-31|06-30|09-30|12-31)", args.quarter):
            raise Invalid("Use YYYY-MM-DD for a quarter end")
        page = read(PAGE, timeout=15).decode("utf-8-sig")
        if "</html>" not in page.lower() or re.search(r"""\brel\s*=\s*(?:['"](?:[^'"]*\s)?next(?=[\s'"])|next\b)""", page, re.I):
            raise ValueError("Incomplete or paginated participant listing")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        url, latest, size = resolve(page, args.kind, today)
        raw = read(url, timeout=20, max_bytes=8_000_000)
        if abs(len(raw) - size) > size * 0.05:
            raise ValueError("Download differs from listed size")
        skipped = []
        jurisdictions = {}
        rows = read_rows(raw, args.kind, skipped, jurisdictions)
        if max(row["quarter_end"] for row in rows) != latest.isoformat():
            raise ValueError("CSV and listing dates differ")
        quarter = args.quarter or latest.isoformat()
        period = [row for row in rows if row["quarter_end"] == quarter]
        if not period and not skipped:
            raise Invalid("Quarter absent from the file")
        if period and not set(STATES).issubset(jurisdictions[quarter]):
            raise ValueError("Missing state or territory in quarter")
        code = (args.area or "").strip().casefold()
        matches = [r for r in period if (not args.state or r["state"] == args.state)
                   and (not district or district == plain(r["service_district"]))
                   and (not term or term in plain(r["area"]) or code == r.get("sa2_code", "").casefold())]
        info = meta()
        info.update(listing_url=PAGE, latest_data=latest.isoformat(), quarter_end=quarter,
                    geography=args.kind, boundary_year=2020 if args.kind == "lga" else 2016,
                    total_in_quarter=len(period), matched=len(matches), paging_complete=True, warning=NOTE)
        if skipped:
            info.update(skipped_count=len(skipped), skipped_records=skipped)
            info["warning"] += f" Partial data. Skipped {len(skipped)} records: " + ", ".join(skipped)
            if not matches:
                return error_envelope(6, info["warning"], info)
        if not matches:
            raise Invalid("No matching published area in that quarter. Count unknown.")
        if (today - latest).days > 185:
            info["warning"] += " Latest quarter is over 185 days old. A newer release may exist."
        return result_envelope(matches, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta(),
                              retry_after=exc.retry_after)
    except (ValueError, csv.Error) as exc:
        return error_envelope(6, f"Could not verify quarterly data: {exc}", meta())


def main(argv):
    result = run(argv)
    m = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(TERMS, OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["quarter_end"], m["geography"].upper(), m["boundary_year"], "boundaries.",
              m["matched"], "of", m["total_in_quarter"], "rows. Full quarter scanned.")
        print(m["warning"])
        for r in result["results"]:
            print(r["state"], r["area"], r.get("service_district") or r["sa2_code"], r["participants"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
