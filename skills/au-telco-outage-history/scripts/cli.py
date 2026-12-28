#!/usr/bin/env python3
"""Find historical entries in the Vodafone Australia and Launtel outage registers."""
import argparse
import html
import unicodedata
import csv
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402


SOURCES = {
    "vodafone": ("https://www.vodafone.com.au/content/dam/vha/documents/others/network-outage-register.csv",
                 "Vodafone Australia", "© 2020 TPG Telecom Ltd. Own information and research only."),
    "launtel": ("https://outageregister.launtel.net.au/data/outage-register.csv",
                "Launtel", "© Launtel. No open licence identified."),
}
MINIMUM = {"vodafone": 8, "launtel": 3}
STATES = {
    "australian capital territory": "ACT", "new south wales": "NSW",
    "northern territory": "NT", "queensland": "QLD", "south australia": "SA",
    "tasmania": "TAS", "victoria": "VIC", "western australia": "WA",
}
HEADERS = (
    "Outage title", "Reference", "Outage type", "Start date of outage", "Start time of outage",
    "End date of outage", "End time of outage", "Duration of outage", "Affected suburb(s)/towns",
    "Affected State(s)/Territories", "Affected postcode(s)", "Types of services affected",
    "Number of each type of service affected", "Number of premises affected",
    "Carrier or carriage service provider responsible for resolving outage", "Cause (high-level)",
    "Cause (related to a natural event or weather)", "Additional Information",
    "Date entry first published", "Date entry last rectified (if relevant)",
)
KEYS = ("title", "reference", "outage_type", "start_date", "start_time", "end_date", "end_time",
        "duration", "areas", "states", "postcodes", "services", "service_counts", "premises", "resolver",
        "cause", "weather_or_natural_event", "additional_information", "published", "rectified")
NOTE = ("Historical entries only. Current status, register freshness and individual impacts unknown. "
        "Only explicit text matches are returned. Wider incidents can omit local places and postcodes.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def parse_date(value):
    return datetime.strptime(value, "%d/%m/%Y").date()


def check(row, provider, today):
    first, last = map(parse_date, (row["start_date"], row["end_date"]))
    published = parse_date(row["published"])
    updated = parse_date(row["rectified"]) if row["rectified"] else published
    warnings = []
    if last < first or max(last, published, updated) > today:
        raise ValueError("Invalid outage dates")
    if published < last or updated < published:
        warnings.append("Publication or correction date out of sequence. Check original register.")
    if provider == "vodafone":
        fmt = "%H:%M:%S"
        duration = re.fullmatch(r"(\d+) hr (\d+) min", row["duration"])
        if not duration:
            raise ValueError("Unknown duration format")
        reported = timedelta(hours=int(duration[1]), minutes=int(duration[2]))
        if ":" in row["postcodes"]:
            warnings.append("Ambiguous postcode delimiter. No range expansion.")
    else:
        fmt = "%H:%M AEST"
        if not re.fullmatch(r"\d+\.\d{2}", row["duration"]):
            raise ValueError("Unknown duration format")
        reported = timedelta(hours=float(row["duration"]))
    start = datetime.combine(first, datetime.strptime(row["start_time"], fmt).time())
    end = datetime.combine(last, datetime.strptime(row["end_time"], fmt).time())
    if end < start:
        raise ValueError("Unexpected event time order")
    if abs((end - start) - reported) > timedelta(seconds=30):
        warnings.append("Reported duration differs from printed clock interval. Use source values with caution.")
    row["warnings"] = warnings
    return max(last, published, updated)


def is_header(fields):
    return [v.casefold().replace("‑", "-") for v in fields] == [v.casefold() for v in HEADERS]


def parse(raw, provider, today):
    if not raw.endswith("\n"):
        raise ValueError("Incomplete outage register")
    reader = csv.reader(io.StringIO(raw.lstrip("\ufeff"), newline=""), strict=True)
    header = next(reader, [])
    if not is_header(header):
        raise ValueError("Changed outage register fields")
    rows = []
    dates = []
    refs = set()
    skipped = []
    for fields in reader:
        if len(fields) == len(KEYS) and not any(fields):
            continue
        if (len(fields) < 2 or is_header(fields)
                or re.fullmatch(r"(?:next page|page\s+\d+(?:\s+of\s+\d+)?)", fields[0].strip(), re.I)):
            raise ValueError("Unexpected register layout")
        ref = fields[1].strip()
        if ref and ref in refs:
            raise ValueError("Duplicate outage reference")
        refs.add(ref)
        row = dict(zip(KEYS, fields))
        try:
            if (len(fields) != len(KEYS)
                    or any("\ufffd" in v or "\x00" in v for v in fields)
                    or any(not v.strip() for k, v in row.items() if k not in ("rectified", "additional_information"))
                    or row["outage_type"].casefold() not in ("major outage", "significant local outage")):
                raise ValueError("Missing or unexpected entry")
            dates.append(check(row, provider, today))
        except (ValueError, OverflowError):
            skipped.append(ref or f"CSV line {reader.line_num}")
            continue
        rows.append(row)
    return rows, max(dates).isoformat() if dates else None, skipped


def state_codes(row):
    return re.findall(r"[A-Z]+", row["states"].upper())


def matches(row, query):
    if query.isdecimal() and len(query) == 4:
        return query in re.findall(r"(?<!\d)\d{4}(?!\d)", row["postcodes"])
    term = plain(query)
    if query.upper() in STATES.values():
        return query.upper() in state_codes(row)
    if term in STATES and STATES[term] in state_codes(row):
        return True
    return term == plain(row["reference"]) or any(term in plain(row[k]) for k in ("areas", "title"))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("provider", choices=SOURCES)
    parser.add_argument("query", help="area or title fragment, state name or code, four-digit postcode or exact reference")
    parser.add_argument("--json", action="store_true")
    url, owner, licence = SOURCES["vodafone"]
    skipped = []
    try:
        args = parser.parse_args(argv)
        url, owner, licence = SOURCES[args.provider]
        query = args.query.strip().casefold()
        if not plain(query) or (query.isdecimal() and len(query) != 4):
            raise Invalid("Enter area, title, state name or code, four-digit postcode or reference including any #")
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[urlsplit(url).hostname],
                                             timeout=15, max_bytes=2_000_000, expect_json=False)
        if final.partition("#")[0].removesuffix("/") != url:
            raise ValueError("Redirect changed the outage register")
        raw = body.decode("utf-8", "replace")
        today = datetime.now(timezone(timedelta(hours=11))).date()
        rows, latest, skipped = parse(raw, args.provider, today)
        selected = [r for r in rows if matches(r, query)]
        state = STATES.get(plain(query))
        if state:
            for row in selected:
                if state not in state_codes(row):
                    row["warnings"].append(f"Text match only. The affected states column does not list {state}.")
        if skipped:
            warning = f"Skipped {len(skipped)} unreadable entries: " + ", ".join(skipped)
            if not selected:
                raise ValueError(warning)
        if rows and not selected:
            raise Invalid("No matching published record. Outage history unknown.")
    except (ValueError, OverflowError, csv.Error, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        message = f"Outage history unknown. Check the register: {exc}"
        if code in (4, 5):
            message += " Some cloud requests fail. Try a home connection."
        if "--json" in argv:
            meta = provenance(url, owner, licence=licence)
            if skipped:
                meta.update(partial=True, skipped_count=len(skipped), skipped_ids=skipped)
            print(json.dumps(error_envelope(code, message, meta,
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    meta = provenance(url, owner, licence=licence, latest_data=latest)
    basis = ("Time zone unknown. Duration as printed in hours and minutes." if args.provider == "vodafone"
             else "AEST (UTC+10). Duration in hours.")
    meta.update(total=len(rows) + len(skipped), returned=len(selected), paging_complete=True, warning=NOTE,
                date_basis="Latest register event end, publication or correction. Day/month/year in rows. " + basis)
    if skipped:
        meta.update(partial=True, skipped_count=len(skipped), skipped_ids=skipped)
        meta["warning"] += " " + warning + ". Latest date covers readable entries only."
    if not rows:
        meta["partial"] = True
        meta["warning"] += " No outage records listed. The file may be incomplete. Outage history unknown."
    if meta["total"] < MINIMUM[args.provider]:
        meta["warning"] += " Register shorter than the verified sample. Older events may have expired or records may be missing."
    if args.json:
        print(json.dumps(result_envelope(selected, meta), ensure_ascii=False))
    else:
        print(owner, url, "retrieved", meta["retrieved_at"], licence)
        print(len(selected), "of", meta["total"], "|", latest or "unknown", meta["date_basis"])
        print(meta["warning"])
        for row in selected:
            print(row["reference"], row["title"], row["outage_type"], row["states"], sep=" | ")
            print(row["start_date"], row["start_time"], "to", row["end_date"], row["end_time"], row["duration"])
            print(row["cause"], row["services"], row["service_counts"], "premises", row["premises"], sep=" | ")
            print("Resolver", row["resolver"], "| Natural event or weather", row["weather_or_natural_event"])
            if row["additional_information"]:
                print(row["additional_information"])
            print("Published", row["published"], "corrected", row["rectified"] or "unspecified")
            for warning in row["warnings"]:
                print(warning)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
