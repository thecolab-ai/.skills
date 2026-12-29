#!/usr/bin/env python3
"""Canonical Python CLI for au-grid-batteries."""
from __future__ import annotations

import html
import unicodedata
import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from html.parser import HTMLParser
from urllib.parse import urlsplit
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://cer.gov.au/markets/reports-and-data/utility-scale-battery-storage-data"
PUBLISHER = "Clean Energy Regulator"
LICENCE = "Creative Commons Attribution 4.0 International"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


STAGES = {"In service battery storage systems": "in-service",
          "Committed battery storage systems": "committed"}
STATES = ("NSW", "QLD", "VIC", "SA", "WA", "TAS", "ACT", "NT")
WARNING = ("Historical CER snapshot. Current operation and coverage unknown. "
           "Project stages and capacities may be revised. Postcodes as printed.")


class Projects(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = {}
        self.text = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("a", "link") and "next" in (attrs.get("rel") or "").lower().split():
            raise ValueError("Unexpected pagination on CER page")
        if tag != "data-vis-wrapper":
            return
        title = (attrs["chart-title"] or "").strip()
        if not title:
            raise ValueError("Missing CER table title")
        stage = STAGES[title]
        rows = json.loads(attrs["raw-data"])
        if stage in self.tables or not isinstance(rows, list):
            raise ValueError(f"Missing or duplicate {stage} data")
        self.tables[stage] = rows

    def handle_data(self, data):
        self.text.append(data.replace("\u200b", ""))


def check_url(url, final):
    target = urlsplit(final)
    paths = {urlsplit(url).path}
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


def capacity(value):
    if not re.fullmatch(r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)\.[0-9]{2}", value):
        raise ValueError("Invalid reported capacity")
    return value.replace(",", "")


def project(stage, raw, month):
    if not isinstance(raw, dict) or not all(isinstance(v, str) and v.strip() for v in raw.values()):
        raise ValueError("Invalid battery fields")
    row = {k: v.strip() for k, v in raw.items()}
    power = capacity(row["Power capacity (MW)"])
    storage = capacity(row["Storage capacity (MWh)"])
    if row["State"] not in STATES or Decimal(power) < 5 or Decimal(storage) <= 0:
        raise ValueError("Unexpected state or capacity")
    result = dict(name=row["Storage name"], stage=stage, state=row["State"],
                  power_mw=power, storage_mwh=storage)
    if stage == "in-service":
        stamp = datetime.strptime(row["Completion date"], "%d/%m/%Y").date()
        if not re.fullmatch(r"[0-9]{4}" if row["State"] != "NT" else r"[0-9]{3,4}", row["Postcode"]):
            raise ValueError("Unexpected postcode")
        result.update(postcode_raw=row["Postcode"], completion_date=stamp.isoformat())
    else:
        stamp = datetime.strptime(row["Committed date"], "%b-%Y").date()
        result.update(committed_month=stamp.strftime("%Y-%m"))
    if stamp.strftime("%Y-%m") > month:
        raise ValueError("Project date follows reporting month")
    return result


def check_empty_csv(page, slug):
    # Even fully quoted, the published CSV header fits in half a KiB.
    # A larger download contradicts an empty embedded table.
    pattern = (r"""<a\b[^>]*\shref\s*=\s*["'](?:https://cer\.gov\.au)?/document/"""
               + re.escape(slug) + r"""(?:-\d+)?/?["'][^>]*>(.*?)</a>""")
    for label in re.findall(pattern, page, re.I | re.S):
        size = re.search(r"([0-9.]+)\s+KB CSV", label, re.I)
        if size and float(size[1]) > 0.5:
            raise ValueError("Empty table conflicts with advertised CSV size")


def parse(body, today):
    body = visible_html(body)
    if not body.rstrip().lower().endswith("</html>") or "\ufffd" in body:
        raise ValueError("Incomplete or corrupt battery page")
    parser = Projects()
    parser.feed(body)
    parser.close()
    if set(parser.tables) != set(STAGES.values()):
        raise ValueError("Expected both battery tables")
    for stage, records in parser.tables.items():
        if not records:
            slug = "utility-scale-battery-storage-systems-" + ("service" if stage == "in-service" else stage)
            check_empty_csv(body, slug)
    text = " ".join(" ".join(parser.text).split())
    dates = re.findall(r"This data is current as at ([A-Za-z]+ \d{4})", text)
    if len(dates) != 1:
        raise ValueError("Missing or ambiguous reporting month")
    stamp = datetime.strptime(dates[0], "%B %Y").date()
    age = (today.year - stamp.year) * 12 + today.month - stamp.month
    if age < 0:
        raise ValueError(f"Future reporting month {dates[0]}")
    month = stamp.strftime("%Y-%m")
    rows, skipped = [], []
    for stage, records in parser.tables.items():
        parsed = []
        seen = set()
        missing_column = False
        for number, raw in enumerate(records, 1):
            try:
                record = project(stage, raw, month)
            except (KeyError, ValueError) as exc:
                missing_column |= isinstance(exc, KeyError)
                name = raw.get("Storage name") if isinstance(raw, dict) else None
                name = (name.strip() or None) if isinstance(name, str) else None
                skipped.append(dict(stage=stage, row=number, name=name, reason=str(exc)))
                continue
            signature = tuple(record.items())
            if signature in seen:
                skipped.append(dict(stage=stage, row=number, name=record["name"], reason="repeated record"))
                continue
            seen.add(signature)
            parsed.append((number, record))
        # One malformed value is recoverable. A missing column throughout
        # a table or a whole series of unreadable rows is a schema failure.
        if not parsed and (missing_column or len(records) > 1):
            raise ValueError(f"Unrecognisable {stage} table")
        # A conflicting identity cannot be resolved by taking the first row.
        keys = Counter((r["name"], r["state"]) for _, r in parsed)
        for number, r in parsed:
            if keys[(r["name"], r["state"])] > 1:
                skipped.append(dict(stage=stage, row=number, name=r["name"], reason="duplicate identity"))
            else:
                rows.append(r)
    if not rows and skipped:
        raise ValueError("No readable projects")
    return month, rows, age > 4, skipped


def today():
    return datetime.now(timezone.utc).date()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--stage", type=lambda s: plain(s).replace(" ", "-"), choices=list(STAGES.values()))
    parser.add_argument("--state", type=state_code, choices=STATES)
    parser.add_argument("--name", help="part of project name")
    parser.add_argument("--postcode", help="in-service postcode, including three-digit NT entries")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-grid-batteries: {message} ({SOURCE_URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        if args.name is not None and not plain(args.name):
            raise InputError("Supply non-empty filters")
        if args.postcode is not None:
            if not re.fullmatch(r"[0-9]{4}|8[0-9]{2}", args.postcode) or args.stage == "committed":
                raise InputError("Supply an in-service postcode (four digits or three for NT)")
            args.postcode = args.postcode.zfill(4)
            args.stage = "in-service"
        text = fetch_text(SOURCE_URL, allowed_hosts={"cer.gov.au"}, timeout=15, max_bytes=2_000_000)
        as_at, rows, old, skipped = parse(text, today())
        selected = [r for r in rows if (not args.stage or args.stage == r["stage"])
                    and (not args.state or args.state == r["state"])
                    and (not args.postcode or args.postcode == r["postcode_raw"].zfill(4))
                    and (not args.name or plain(args.name) in plain(r["name"]))]
        empty = sorted(set(STAGES.values()) - {r["stage"] for r in rows + skipped})
        if not selected and any(args.stage in (None, r["stage"]) for r in skipped):
            raise ValueError(f"Cannot verify matches with {len(skipped)} skipped projects")
        if rows and not selected and args.stage not in empty:
            raise InputError(f"No matching projects in the {as_at} snapshot. {WARNING}")
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, TypeError, RecursionError, ArithmeticError, AssertionError) as exc:
        return fail(6, f"Invalid CER project data: {exc}")

    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=as_at)
    meta.update(total=len(rows), returned=len(selected), totals_by_stage=Counter(r["stage"] for r in rows),
                complete=not skipped, skipped=len(skipped), skipped_rows=skipped,
                warning=WARNING + (" Stale reporting period. Check for a newer release." if old else ""))
    if skipped:
        meta["warning"] += f" Partial results. Skipped {len(skipped)} projects."
    if empty:
        meta["warning"] += " No projects listed for " + ", ".join(empty) + ". Coverage unknown."
    if args.json:
        print(json.dumps(result_envelope(selected, meta), ensure_ascii=False))
    else:
        print(f"CER reporting month {as_at} | {len(selected)}/{len(rows)} rows, both tables read. {meta['warning']}")
        for s in skipped:
            print(f"Skipped {s['stage']} row {s['row']} | {s['name'] or 'unknown'} | {s['reason']}")
        for r in selected:
            if r["stage"] == "in-service":
                extra = f"completed {r['completion_date']} | postcode as printed {r['postcode_raw']}"
            else:
                extra = f"commitment {r['committed_month']}"
            print(f"{r['stage']} | {r['name']} | {r['state']} | {r['power_mw']} MW | "
                  f"{r['storage_mwh']} MWh | {extra}")
        print(f"Retrieved {meta['retrieved_at']} from {SOURCE_URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
