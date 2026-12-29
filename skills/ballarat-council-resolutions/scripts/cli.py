#!/usr/bin/env python3
"""Search the City of Ballarat historical council resolutions register."""
import html
import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.ballarat.vic.gov.au"
API = "https://data.ballarat.vic.gov.au/api/explore/v2.1/catalog/datasets/council-resolutions"
FIELDS = ("meeting_date", "resolution_number", "topic", "resolution_description")
ROLES = ("moved", "seconded", "responsible_officer")
EXPORT = API + "/exports/json?select=" + ",".join(FIELDS + ROLES)
ZONE = "Australia/Melbourne"
NOTE = ("Historical register only. It can lag meeting minutes. Rows may be fragments, repeated numbers "
        "or lost motions. Preserve labels. Missing fields are unknown. No outcome or current effect inferred.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def number_key(value):
    # Keep punctuation in identifiers, including the register's trailing backtick.
    return " ".join(word.strip("\"'“”‘’") for word in (value or "").casefold().split()).strip()


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--meeting", help="Local meeting date YYYY-MM-DD")
    group.add_argument("--number", help="Resolution number, e.g. R107/16 or R107/16 LOST")
    group.add_argument("--search", help="Substring of topic or resolution text")
    parser.add_argument("--limit", type=int, default=20, help="Maximum rows to display (default 20)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.limit < 1:
        raise Invalid("Use a positive limit")
    if args.meeting is not None:
        try:
            if date.fromisoformat(args.meeting).isoformat() != args.meeting:
                raise ValueError
        except ValueError:
            raise Invalid("Use a valid YYYY-MM-DD meeting date")
    elif not (number_key(args.number) if args.number is not None else plain(args.search)):
        raise Invalid("Supply a number or search term")
    return args


def by_number(records, number, meta):
    # Keep the source's labels (including line breaks) in the returned rows.
    term = number_key(number)
    exact, padded = [], []
    for row in records:
        label = number_key(row["resolution_number"])
        if not term.endswith(" lost"):
            label = label.removesuffix(" lost")
        if label == term:
            exact.append(row)
        elif (re.fullmatch(r"r[0-9]+/[0-9]{2}(?: lost)?", label)
              and re.sub(r"^r0+(?=[0-9])", "r", label) == term):
            padded.append(row)
    if exact or not padded:
        return exact
    labels = {row["resolution_number"] for row in padded}
    if len(labels) != 1:
        raise Invalid("Multiple zero-padded labels match. Supply the printed resolution number.")
    meta["note"] += " Matched a printed number with leading zeros."
    return padded


def matches(row, args):
    if args.meeting:
        return row["meeting_date"] == args.meeting
    term = plain(args.search)
    return any(term in plain(row[k] or "") for k in ("topic", "resolution_description"))


def field_text(value):
    if value is None:
        return None
    if not isinstance(value, str) or "\ufffd" in value:
        raise ValueError
    return value.strip() or None


def parse(rows, count, through):
    if not isinstance(rows, list) or type(count) is not int or count < 0 or len(rows) != count:
        raise ValueError("Empty or incomplete register export")
    records, skipped, role_issues = [], [], []
    for pos, raw in enumerate(rows, 1):
        try:
            row = {key: field_text(raw[key]) for key in FIELDS}
            if row["meeting_date"]:
                day = date.fromisoformat(row["meeting_date"])
                if day.isoformat() != row["meeting_date"] or day > through:
                    raise ValueError
            if not (row["resolution_number"] or row["meeting_date"] and row["topic"]):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            skipped.append(pos)
            continue
        # A damaged optional column must not hide a verifiable motion.
        for key in ROLES:
            try:
                row[key] = field_text(raw[key])
            except (KeyError, ValueError):
                row[key] = None
                if not role_issues or role_issues[-1] != pos:
                    role_issues.append(pos)
        records.append(row)
    if rows and not any(all(row[k] for k in FIELDS) for row in records):
        raise ValueError("No complete council resolution records")
    records.sort(key=lambda row: row["meeting_date"] or "", reverse=True)
    return records, skipped, role_issues


def unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return record


def get(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=8_000_000,
                                        accept="application/json,*/*", expect_json=True)
    source, target = urlsplit(url), urlsplit(final)
    if (target._replace(query="", fragment="") != source._replace(query="")
            or sorted(parse_qsl(target.query, keep_blank_values=True)) !=
            sorted(parse_qsl(source.query, keep_blank_values=True))):
        raise ValueError("Unexpected Ballarat dataset or query redirect")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)


def read(argv):
    meta = provenance(EXPORT, "City of Ballarat", licence="CC BY 3.0 Australia")

    try:
        args = arguments(argv)
        info = get(API)
        if not isinstance(info, dict) or info.get("data_visible", True) is not True or "error" in info:
            raise ValueError("Dataset unavailable")
        if info["dataset_id"] != "council-resolutions":
            raise ValueError("Unexpected council dataset")
        source = info["metas"]["default"]
        stamp = source["modified"]
        if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:Z|\+00:00)", stamp):
            raise ValueError("Unexpected register modification time")
        modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if modified > datetime.now(timezone.utc):
            raise ValueError("Future register modification time")
        through = modified.astimezone(ZoneInfo(ZONE)).date()
        records, skipped, role_issues = parse(get(EXPORT), source["records_count"], through)
        meta["note"] = NOTE
        if role_issues:
            meta["note"] += " Missing or invalid role fields are shown as unknown."
        found = by_number(records, args.number, meta) if args.number else [row for row in records if matches(row, args)]
        incomplete = sum(any(row[k] is None for k in FIELDS) for row in records)
        results = found[:args.limit]
        meta.update(latest_data=stamp, metadata_url=API, time_zone=ZONE, latest_meeting=records[0]["meeting_date"] if records else None,
                    total=source["records_count"], paging_complete=True, matched=len(found), returned=len(results),
                    truncated=len(results) < len(found), incomplete_records=incomplete, skipped_count=len(skipped),
                    skipped_positions=skipped, role_issue_positions=role_issues,
                    partial=bool(skipped or incomplete or role_issues or len(results) < len(found)))
        if not records:
            meta["note"] += " None listed in this register. Resolution history unknown."
        elif not found and skipped:
            raise ValueError("Skipped rows may contain matching resolutions")
        elif not found:
            raise Invalid("No matching verified row in this historical snapshot. Coverage may be incomplete.")
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Melbourne time zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source request failed: {exc}", meta, retry_after=exc.retry_after)
    except (KeyError, TypeError, ValueError) as exc:
        return error_envelope(6, f"Cannot verify Ballarat resolutions: {exc}", meta)


def main(argv):
    data = read(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"City of Ballarat | {EXPORT} | retrieved {meta['retrieved_at']}")
        print(f"Modified {meta['latest_data']} | Last listed meeting {meta['latest_meeting'] or 'unknown'} ({ZONE})")
        print(f"{meta['returned']} of {meta['matched']} matches | {meta['total']} source rows | {meta['note']}")
        if meta["partial"]:
            print(f"Partial. Register has {meta['incomplete_records']} incomplete rows, "
                  f"{meta['skipped_count']} skipped at positions {meta['skipped_positions']}.")
        if meta["role_issue_positions"]:
            print(f"Missing or invalid role fields at positions {meta['role_issue_positions']}.")
        if meta["truncated"]:
            print("More matches available. Increase --limit.")
        for row in data["results"]:
            print("\n" + " | ".join(row[k] or "unknown" for k in FIELDS[:3]))
            print(f"Moved by {row['moved'] or 'unknown'} | Seconded by {row['seconded'] or 'unknown'}"
                  f" | Responsible officer {row['responsible_officer'] or 'unknown'}")
            print(row["resolution_description"] or "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
