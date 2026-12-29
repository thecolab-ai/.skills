#!/usr/bin/env python3
"""Read one of ABN Lookup's deductible gift recipient listings."""
import argparse
from datetime import date, datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Australian Government ABN Lookup"
ROOT = "https://abr.business.gov.au/Tools/"
SOURCE = ROOT + "DgrListing"
URLS = {"entities": ROOT + "DownloadDgrEndorsed", "funds": ROOT + "DownloadDgrFunds"}
LICENCE = "No open reuse licence identified. See ABN Lookup disclaimer."
NOTE = ("One DGR list only. A fund record does not establish endorsement of its operator. "
        "Check the ABN status separately. DGR status dates can be in the future. "
        "Blank names and locations are unknown. No determination of deductibility.")
WIDTHS = {"entities": (11, 10, 15, 5, 12, 200, 11, 49), "funds": (11, 10, 20, 5, 12, 221, 200, 11)}
HEADERS = {
    "entities": ["ABN", "ABN Status", "DGR Status Date", "State", "Postcode", "Entity Name", "Item", "ItemType"],
    "funds": ["ABN", "ABN Status", "Fund DGR Status Date", "State", "Postcode", "DGR Fund Name", "Entity Name", "Item"]
}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-_\u2010-\u2015\u2212]", " ", text.replace(".", "")).casefold().split())


def name_forms(name):
    # Retain joined initials (A.C.T.) and allow word boundaries (St.Philip's).
    joined = plain(name)
    if "." in name:
        spaced = plain(name.replace(".", " "))
        if spaced != joined:
            return joined, spaced
    return (joined,)


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("listing", choices=URLS)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--abn", help="11-digit ABN, spaces optional")
    group.add_argument("--name", help="part of the entity or fund name")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.abn is not None:
        args.abn = "".join(args.abn.split())
        if not re.fullmatch("[0-9]{11}", args.abn):
            raise InvalidInput("Use the full 11-digit ABN")
    else:
        args.name_forms = name_forms(args.name)
        args.name = args.name_forms[0]
        if not 1 <= len(args.name) <= 221 or not args.name.isprintable() or not any(c.isalnum() for c in args.name):
            raise InvalidInput("Use a name fragment up to 221 characters")
    if not 1 <= args.limit <= 50 or not 0 <= args.offset < 100000:
        raise InvalidInput("Use limit 1–50 and offset 0–99999")
    return args


def split(line, widths):
    if len(line) != sum(widths) + len(widths) - 1:
        raise ValueError("unexpected record width")
    fields = []
    pos = 0
    for width in widths:
        fields.append(line[pos:pos + width].strip() or None)
        pos += width
        if pos < len(line) and line[pos] != " ":
            raise ValueError("shifted DGR column")
        pos += 1
    return fields


def parse(text, args, today):
    lines = text.splitlines()
    while lines and not lines[-1].strip():
        lines.pop()
    if len(lines) < 5 or lines[-3].strip():
        raise ValueError("incomplete report")
    footer = re.fullmatch(r"\(([0-9]+) rows affected\)", lines[-2])
    report = re.fullmatch(r"This Report Run at:\s+(.+)", lines[-1].rstrip())
    if not footer or not report:
        raise ValueError("missing report time or count")
    stamp = datetime.strptime(report[1], "%b %d %Y %I:%M%p").date()
    if (today - stamp).days < -1:
        raise ValueError("report future dated")

    mode = args.listing
    widths = WIDTHS[mode]
    # The 321st character in the entity layout wraps onto a separate line.
    body = lines[:-3]
    if mode == "entities":
        if len(body) % 2 or body[1:4:2] != [" ", "-"]:
            raise ValueError("unexpected wrapped entity records")
        wraps = body[5::2]
        body = body[::2]
    if (len(body) <= 2 or len(body) - 2 != int(footer[1]) or split(body[0], widths) != HEADERS[mode]
            or body[1] != " ".join("-" * n for n in widths)):
        raise ValueError("report columns or row count changed")
    matches = []
    unnamed = 0
    skipped = []
    for number, line in enumerate(body[2:], 1):
        try:
            if mode == "entities" and wraps[number - 1] != " ":
                raise ValueError("unexpected record wrap")
            abn, status, effective, state, postcode, a, b, c = split(line, widths)
            if mode == "funds":
                fund, entity, item, kind = a, b, c, None
            else:
                fund, entity, item, kind = None, a, b, c
            if (not re.fullmatch("[0-9]{11}", abn or "") or status not in ("Active", "Cancelled")
                    or not entity or not item or (mode == "entities" and not kind)
                    or not effective or date.fromisoformat(effective).isoformat() != effective):
                raise ValueError("incomplete or changed DGR record")
        except ValueError:
            label = f"row {number}"
            if re.match(r"[0-9]{11} ", line):
                label += f" (ABN {line[:11]})"
            skipped.append(label)
            continue
        if mode == "funds" and fund is None:
            unnamed += 1
        if args.abn and args.abn != abn:
            continue
        if args.name and not any(term in form for n in (entity, fund) if n
                                 for form in name_forms(n) for term in args.name_forms):
            continue
        row = dict(abn=abn, abn_status=status, dgr_status_date=effective, entity_name=entity,
                   state=state, postcode=postcode, item=item)
        if mode == "funds":
            row["fund_name"] = fund
        else:
            row["item_type"] = kind
        matches.append(row)
    if len(skipped) == len(body) - 2:
        raise ValueError("no readable DGR records")
    info = dict(report_rows=len(body) - 2, report_run=report[1], report_zone=None, latest_data=stamp.isoformat(),
                skipped_count=len(skipped), skipped_records=skipped)
    if mode == "funds":
        info["missing_fund_names_in_file"] = unnamed
    return matches, info


def run(argv, today=None):
    url = SOURCE
    try:
        args = arguments(argv)
        url = URLS[args.listing]
        data, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"abr.business.gov.au"}, timeout=30, max_bytes=15000000)
        if final != url:
            raise ValueError("unexpected DGR redirect")
        today = today or datetime.now(timezone.utc).date()
        rows, info = parse(data.decode("utf-8-sig"), args, today)
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(info, listing=args.listing, total=len(rows), offset=args.offset, warning=NOTE)
        if info["skipped_count"]:
            warning = f"Skipped {info['skipped_count']} unreadable records: {', '.join(info['skipped_records'])}."
            meta["warning"] += " " + warning + " Matches may be incomplete."
            if args.offset >= len(rows):
                return error_envelope(6, warning + " Cannot verify this page of matches.", meta)
        if (today - datetime.fromisoformat(info["latest_data"]).date()).days > 2:
            meta["warning"] += " Report is over two days old. Status may have changed."
        if args.offset >= len(rows):
            return error_envelope(2, "No match at this offset in this listing. DGR status unknown.", meta)
        page = rows[args.offset:args.offset + args.limit]
        end = args.offset + len(page)
        meta.update(returned=len(page), next_offset=end if end < len(rows) else None, paging_finished=end == len(rows))
        return result_envelope(page, meta)
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify DGR listing. {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{listing} · {report_run} (zone unknown) · {returned} of {total} matches".format(**meta))
        print(meta["warning"])
        if "missing_fund_names_in_file" in meta:
            print("Blank fund names in file", meta["missing_fund_names_in_file"])
        for row in data["results"]:
            print(" | ".join(f"{k}={v if v is not None else 'unknown'}" for k, v in row.items()))
        if meta["next_offset"] is not None:
            print("Continue with --offset", meta["next_offset"])
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
