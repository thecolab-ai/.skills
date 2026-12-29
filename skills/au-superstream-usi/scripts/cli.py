#!/usr/bin/env python3
"""Read APRA fund products from the Super Fund Lookup daily USI extract."""
import unicodedata
import html
import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Australian Business Register, Australian Taxation Office"
SOURCE = "https://superfundlookup.gov.au/Tools/DownloadUsiList"
URL = SOURCE + "?download=usi"
LICENCE = "No open reuse licence identified. See Super Fund Lookup disclaimer."
NOTE = ("Reference only. Y means the fund asks employers to contact it first, N means no restriction "
        "indicated. Keep dates as published, including 9999-12-31. The Fund Validation Service may differ. "
        "No payment instructions or assessment of member or employer eligibility.")
HEADERS = ("ABN", "FundName", "USI", "ProductName", "ContributionRestrictions", "From", "To")
WIDTHS = (11, 200, 20, 200, 24, 10, 10)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--abn", help="11-digit fund ABN, spaces optional")
    group.add_argument("--usi", help="exact product identifier")
    group.add_argument("--name", help="part of a fund or product name")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.abn is not None:
        args.abn = "".join(args.abn.split())
        if not re.fullmatch("[0-9]{11}", args.abn):
            raise InvalidInput("Use the 11-digit fund ABN")
    elif args.usi is not None:
        args.usi = args.usi.strip()
        if not re.fullmatch("[A-Za-z0-9]{1,20}", args.usi):
            raise InvalidInput("Use a complete USI of up to 20 ASCII letters or digits")
        args.usi = args.usi.upper()
    else:
        args.name = plain(args.name)
        if not 1 <= len(args.name) <= 200 or not args.name.isprintable() or not any(c.isalnum() for c in args.name):
            raise InvalidInput("Use a name fragment up to 200 characters")
    if not 1 <= args.limit <= 50 or not 0 <= args.offset < 100000:
        raise InvalidInput("Use limit 1–50 and offset 0–99999")
    return args


def split(line):
    if len(line) != 481:
        raise ValueError("unexpected record width")
    fields = []
    pos = 0
    for width in WIDTHS:
        cell = line[pos:pos + width]
        pos += width
        if not cell.strip() or (pos < len(line) and line[pos] != " "):
            raise ValueError("empty or shifted column")
        fields.append(cell.strip())
        pos += 1
    return fields


def parse(text, today):
    lines = text.splitlines()
    while lines and not lines[-1].strip():
        lines.pop()
    if (len(lines) < 5 or tuple(split(lines[0])) != HEADERS
            or lines[1] != " ".join("-" * n for n in WIDTHS) or lines[-3].strip()):
        raise ValueError("changed USI extract")
    footer = re.fullmatch(r"\(([0-9]+) rows affected\)", lines[-2])
    report = re.fullmatch(r"This Report Run at:\s+(.+)", lines[-1].rstrip())
    if not footer or int(footer[1]) != len(lines) - 5 or not report:
        raise ValueError("missing report time or row count mismatch")
    stamp = datetime.strptime(report[1], "%b %d %Y %I:%M%p")
    # The file gives no timezone. Allow a day ahead of UTC around midnight.
    if (today - stamp.date()).days < -1:
        raise ValueError("daily report is future dated")
    rows, skipped = [], []
    identifiers = set()
    for number, line in enumerate(lines[2:-3], 3):
        # A conflicting USI still matters when another column is malformed.
        identifier = line[213:233].strip()
        if re.fullmatch("[A-Z0-9]{1,20}", identifier):
            if identifier in identifiers:
                raise ValueError("repeated USI in report")
            identifiers.add(identifier)
        try:
            abn, fund, usi, product, flag, start, end = split(line)
            if (not re.fullmatch("[0-9]{11}", abn) or not re.fullmatch("[A-Z0-9]{1,20}", usi)
                    or not all(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", d) for d in (start, end))
                    or flag not in ("Y", "N") or date.fromisoformat(start) > date.fromisoformat(end)):
                raise ValueError("unverified identifier, restriction or dates")
        except ValueError:
            skipped.append(f"line {number} ({identifier})" if identifier else f"line {number}")
            continue
        rows.append(dict(abn=abn, fund=fund, usi=usi, product=product, contribution_restrictions=flag,
                         from_date=start, to_date=end))
    return rows, stamp.date().isoformat(), report[1], skipped


def name_matches(rows, query):
    # Keep substring searches. Also recognise whole names split differently
    # (Australian Super / AustralianSuper) without joining arbitrary fragments.
    joined = " ?".join(re.escape(c) for c in query if c != " ")
    alternate = re.compile(r"(?<!\w)" + joined + r"(?!\w)")
    for row in rows:
        names = (plain(row["fund"]), plain(row["product"]))
        if any(query in name or alternate.search(name) for name in names):
            yield row


def run(argv, today=None):
    try:
        args = arguments(argv)
        data, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"superfundlookup.gov.au"},
                                             timeout=15, max_bytes=2000000)
        expected, actual = urlsplit(URL), urlsplit(final)
        if (actual.scheme != expected.scheme or actual.netloc.lower() != expected.netloc
                or actual.path.removesuffix("/") != expected.path
                or parse_qsl(actual.query, keep_blank_values=True) != [("download", "usi")]):
            raise ValueError("unexpected download redirect")
        today = today or datetime.now(timezone.utc).date()
        rows, day, stamp, skipped = parse(data.decode("utf-8-sig"), today)
        if args.name:
            hits = list(name_matches(rows, args.name))
        elif args.abn:
            hits = [r for r in rows if r["abn"] == args.abn]
        else:
            hits = [r for r in rows if r["usi"] == args.usi]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=day)
        meta.update(report_run=stamp, report_zone=None, report_rows=len(rows) + len(skipped), layout_url=SOURCE,
                    total=len(hits), offset=args.offset, warning=NOTE)
        if skipped:
            warning = f"Skipped {len(skipped)} report rows: " + ", ".join(skipped)
            meta.update(skipped_count=len(skipped), skipped_records=skipped)
            meta["warning"] += " " + warning
            if not hits:
                return error_envelope(6, "Cannot verify a match. " + warning, meta)
        if args.name and len({r["abn"] for r in hits}) > 1:
            meta["warning"] += " Name matches multiple fund ABNs. Results may include unrelated products."
        if (today - date.fromisoformat(day)).days > 2:
            meta["warning"] += " Report over two days old. Current restrictions unknown."
        if not rows and not args.offset:
            meta["warning"] += " None listed in this report. USI and restrictions unknown."
        elif args.offset >= len(hits):
            return error_envelope(2, "No matching product at this offset. USI and restrictions unknown.", meta)
        page = hits[args.offset:args.offset + args.limit]
        end = args.offset + len(page)
        meta.update(returned=len(page), next_offset=end if end < len(hits) else None, paging_finished=end == len(hits))
        return result_envelope(page, meta)
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify Super Fund Lookup report. {exc}"
    return error_envelope(code, message, provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{report_run} (zone unknown) · {returned} of {total} matches".format(**meta))
        print(meta["warning"])
        for r in data["results"]:
            print("{fund} · ABN {abn} · {product} · USI {usi} · restrictions {contribution_restrictions} · "
                  "{from_date} to {to_date}".format(**r))
        if meta["next_offset"] is not None:
            print("Continue with --offset", meta["next_offset"])
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
