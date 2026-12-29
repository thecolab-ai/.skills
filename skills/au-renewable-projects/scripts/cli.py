#!/usr/bin/env python3
"""Canonical Python CLI for au-renewable-projects."""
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

SOURCE_URL = "https://cer.gov.au/markets/reports-and-data/large-scale-renewable-energy-data"
PUBLISHER = "Clean Energy Regulator"
LICENCE = "Creative Commons Attribution 4.0 International"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


STAGES = {"accredited": "approved", "committed": "committed", "probable": "probable"}
STATES = ("NSW", "QLD", "VIC", "SA", "WA", "TAS", "ACT", "NT")
WARNING = ("Approvals cover only the reporting year. CER tracks public announcements. "
           "Coverage may be incomplete and stages may be revised.")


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
        if not title.startswith("Power stations and projects"):
            return
        stage = STAGES[title.removeprefix("Power stations and projects – ")]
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


def date(raw):
    return datetime.strptime(raw, "%d/%m/%Y").date()


def valid_mw(value):
    return isinstance(value, str) and re.fullmatch(r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)\.[0-9]{3}", value.strip())


def project_name(value):
    if not isinstance(value, str) or value.strip() == "Update/add name in CorrectedPSNames sheet.":
        return None
    return value.strip() or None


def project(stage, raw, as_at):
    if not isinstance(raw, dict) or not all(isinstance(v, str) and v.strip() for v in raw.values()):
        raise ValueError("Invalid project fields")
    row = {k.strip(): v.strip() for k, v in raw.items()}
    approved = stage == "approved"
    name = row["Power station name" if approved else "Project Name"]
    fuel = row["Fuel Source (s)" if approved else "Fuel Source"]
    capacity = row["Installed capacity (MW)" if approved else "MW Capacity"]
    if row["State"] not in STATES or len(raw) != len(row) or not valid_mw(capacity):
        raise ValueError("Unexpected state or MW value")
    result = dict(name=project_name(name) if approved else name, stage=stage, state=row["State"],
                  fuel=fuel, mw=capacity.replace(",", ""))
    if approved:
        approval = date(row["Approval date"])
        start = date(row["Accreditation start date"])
        if approval.year != as_at.year or approval > as_at or not re.fullmatch(r"[0-9]{4}", row["Postcode"]):
            raise ValueError("Unexpected approval date or postcode")
        result.update(code=row["Accreditation code"], postcode=row["Postcode"],
                      approval_date=approval.isoformat(), accreditation_start=start.isoformat())
    elif stage == "committed":
        month = datetime.strptime(row["Committed Date (Month/Year)"], "%b-%Y").date()
        if month > as_at:
            raise ValueError("Future commitment month")
        result.update(committed_month=month.strftime("%Y-%m"))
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
        raise ValueError("Incomplete or corrupt project page")
    parser = Projects()
    parser.feed(body)
    parser.close()
    if set(parser.tables) != set(STAGES.values()):
        raise ValueError("Expected three project tables")
    for stage, records in parser.tables.items():
        if not records:
            slug = "power-stations-and-projects-" + ("accredited" if stage == "approved" else stage)
            check_empty_csv(body, slug)
    text = " ".join(" ".join(parser.text).split())
    dates = re.findall(r"This data is current as of (\d{1,2} [A-Za-z]+ \d{4})", text)
    if len(dates) != 1:
        raise ValueError("Missing or ambiguous reporting date")
    as_at = datetime.strptime(dates[0], "%d %B %Y").date()
    if as_at > today:
        raise ValueError(f"Future reporting date {as_at}")
    summary = re.findall(rf"Approved power stations \(since 1 Jan {as_at.year}\) As at "
                         rf"[0-9,]+ ([0-9,]+\.\d) ([0-9,]+) {dates[0]}\b", text)
    if len(summary) != 1:
        raise ValueError("Missing or inconsistent approved station summary")
    mw, count = [n.replace(",", "") for n in summary[0]]
    rows, skipped = [], []
    for stage, records in parser.tables.items():
        parsed = []
        seen = set()
        missing_column = False
        for number, raw in enumerate(records, 1):
            try:
                record = project(stage, raw, as_at)
            except (KeyError, ValueError) as exc:
                missing_column |= isinstance(exc, KeyError)
                name = raw.get("Power station name", raw.get("Project Name")) if isinstance(raw, dict) else None
                skipped.append(dict(stage=stage, row=number, name=project_name(name), reason=str(exc)))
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
        keys = Counter(r.get("code", (r["name"], r["state"])) for _, r in parsed)
        for number, r in parsed:
            if keys[r.get("code", (r["name"], r["state"]))] > 1:
                skipped.append(dict(stage=stage, row=number, name=r["name"], reason="duplicate identity"))
            else:
                rows.append(r)
    if not rows and skipped:
        raise ValueError("No readable projects")
    if len(parser.tables["approved"]) != int(count):
        raise ValueError("Approved station count inconsistent")
    # Even rows skipped for a bad date or postcode count towards CER's MW total.
    # Match the whitespace trimming used by project(), including on skipped rows.
    known = []
    for raw in parser.tables["approved"]:
        if isinstance(raw, dict):
            values = [v for k, v in raw.items() if k.strip() == "Installed capacity (MW)"]
            if len(values) == 1 and valid_mw(values[0]):
                known.append(Decimal(values[0].replace(",", "")))
    difference = sum(known) - Decimal(mw)
    if difference > Decimal("0.05") or (len(known) == int(count) and difference < Decimal("-0.05")):
        raise ValueError("Approved station total MW inconsistent")
    return as_at, rows, (today - as_at).days > 75, skipped, int(count), mw


def today():
    return datetime.now(timezone.utc).date()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--stage", choices=list(STAGES.values()))
    parser.add_argument("--state", type=state_code, choices=STATES)
    parser.add_argument("--name", help="part of project name")
    parser.add_argument("--fuel", help="exact source label")
    parser.add_argument("--code", help="exact accreditation code in the reporting year's approvals")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-renewable-projects: {message} ({SOURCE_URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        if any(s is not None and not plain(s) for s in (args.name, args.fuel, args.code)):
            raise InputError("Supply non-empty filters")
        if args.code:
            if args.stage and args.stage != "approved":
                raise InputError("Only approved stations have accreditation codes")
            args.stage = "approved"
        text = fetch_text(SOURCE_URL, allowed_hosts={"cer.gov.au"}, timeout=15, max_bytes=2_000_000)
        as_at, rows, old, skipped, count, mw = parse(text, today())
        candidates = [r for r in rows if (not args.stage or args.stage == r["stage"])
                      and (not args.state or args.state == r["state"])
                      and (not args.code or plain(args.code) == plain(r["code"]))
                      and (not args.fuel or plain(args.fuel) == plain(r["fuel"]))]
        selected = [r for r in candidates if not args.name or plain(args.name) in plain(r["name"])]
        empty = sorted(set(STAGES.values()) - {r["stage"] for r in rows + skipped})
        if not selected and any(args.stage in (None, r["stage"]) for r in skipped):
            raise ValueError(f"Cannot verify matches with {len(skipped)} skipped projects")
        unnamed = [r["code"] for r in candidates if r["name"] is None]
        if args.name and unnamed and not selected:
            raise ValueError("Station names unavailable for " + ", ".join(unnamed))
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

    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=as_at.isoformat())
    meta.update(total=len(rows), returned=len(selected), totals_by_stage=Counter(r["stage"] for r in rows),
                complete=not skipped, skipped=len(skipped), skipped_rows=skipped,
                warning=WARNING + (" Stale reporting period. Check for a newer release." if old else ""))
    meta.update(approved_count=count, approved_mw=mw, unnamed_codes=unnamed)
    if unnamed:
        meta["warning"] += " CER left station names unresolved for " + ", ".join(unnamed) + "."
        if args.name:
            meta["complete"] = False
            meta["warning"] += " Partial results. Unnamed stations could also match."
    if skipped:
        meta["warning"] += f" Partial results. Skipped {len(skipped)} projects."
    if empty:
        meta["warning"] += " No projects listed for " + ", ".join(empty) + ". Later changes are unknown."
    if args.json:
        print(json.dumps(result_envelope(selected, meta), ensure_ascii=False))
    else:
        print(f"CER as at {as_at} | {len(selected)}/{len(rows)} rows, all three tables read. {meta['warning']}")
        print(f"National approvals since 1 January {as_at.year}: {count} stations, {mw} MW")
        for s in skipped:
            print(f"Skipped {s['stage']} row {s['row']} | {s['name'] or 'unknown'} | {s['reason']}")
        for r in selected:
            extra = ""
            if r["stage"] == "approved":
                extra = (f" | {r['code']} postcode {r['postcode']} | approved {r['approval_date']}"
                         f" | accreditation start {r['accreditation_start']}")
            elif r["stage"] == "committed":
                extra = f" | commitment {r['committed_month']}"
            print(f"{r['stage']} | {r['name'] or 'Unknown station name'} | {r['state']} | {r['fuel']} | {r['mw']} MW{extra}")
        print(f"Retrieved {meta['retrieved_at']} from {SOURCE_URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
