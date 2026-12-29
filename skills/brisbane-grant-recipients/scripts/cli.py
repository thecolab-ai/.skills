#!/usr/bin/env python3
"""Find published Brisbane City Council grant approvals."""
import argparse
from collections import Counter
import csv
from datetime import date, datetime, timedelta, timezone
from io import StringIO
import json
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch  # noqa: E402

OWNER = "Brisbane City Council"
HOST = "data.brisbane.qld.gov.au"
URL = "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/grants-recipients"
DOWNLOAD = URL + "/exports/csv?delimiter=%2C"
FIELDS = ["index", "group", "grant", "grant_round", "organisation_recipient", "project",
          "amount_approved", "abn", "grant_list"]
NOTICE = ("Some recipients are withheld for privacy. Approved AUD amounts are published text, "
          "not payments. Keep multiple values together. Missing amounts are unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def checked_bytes(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != requested.hostname
            or actual.port not in (None, 443) or actual.username is not None):
        raise ValueError("Unexpected response origin")
    if (actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True))
            != sorted(parse_qsl(requested.query, keep_blank_values=True))):
        raise ValueError("Redirect changed the source path or query")
    return body


def fetch_json(url, **options):
    body = checked_bytes(url, accept="application/json,*/*", expect_json=True, **options)
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict):
        links = data.get("links")
        more = (isinstance(links, dict) and links.get("next")) or (
            isinstance(links, list) and any(isinstance(link, dict) and link.get("rel") == "next" for link in links)
        )
        if ("error" in data or data.get("errors") or data.get("next") or more
                or data.get("data_visible", True) is not True or data.get("success") is False):
            raise ValueError("Council returned an error, hidden data or an incomplete page")
    return data


class Invalid(ValueError):
    pass


class Inconclusive(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def search_key(value):
    return plain(value.replace("/", " "))


def verify(ok):
    if not ok:
        raise ValueError("Unexpected register format")


def metadata(catalogue, today):
    main = catalogue["metas"]["default"]
    info = catalogue["metas"]["custom"]
    verify(catalogue["dataset_id"] == "grants-recipients" and main["publisher"] == OWNER
           and main["license"] == "CC BY 4.0" and [f["name"] for f in catalogue["fields"]] == FIELDS)
    total = main["records_count"]
    verify(type(total) is int and total >= 0)
    stamp = date.fromisoformat(info["last-updated-custom"])
    end = date.fromisoformat(info["data-temporal-coverage-to-custom"])
    due = date.fromisoformat(info["update-due-custom"])
    verify(end <= stamp <= today and end.month == 6 and end.day == 30)
    credit, = main["attributions"]
    verify(OWNER in credit)
    meta = provenance(URL, OWNER, licence=credit + " | CC BY 4.0", latest_data=stamp.isoformat())
    warnings = [NOTICE]
    if today > due or (today - stamp).days > 366:
        warnings.append("Potentially stale. Check the update due date and coverage before quoting.")
    meta.update(total=total, coverage_end=end.isoformat(), update_due=due.isoformat(),
                download_url=DOWNLOAD, currency="AUD", warnings=warnings)
    return meta


def valid_round(value):
    return bool(re.fullmatch(r"20\d\d-\d\d", value)) and (int(value[:4]) + 1) % 100 == int(value[-2:])


def parse_round(value):
    match = re.fullmatch(r"(20[0-9]{2})\s*[-/\u2010-\u2015\u2212]\s*([0-9]{2}|[0-9]{4})", value.strip())
    if match:
        start, end = match.groups()
        if str(int(start) + 1).endswith(end):
            return f"{start}-{end[-2:]}"
    raise Invalid("Use consecutive years, for example 2024-25")


def select(text, meta, args):
    reader = csv.reader(StringIO(text.removeprefix("\ufeff"), newline=""), strict=True)
    verify(next(reader, None) == FIELDS)
    if not meta["total"]:
        verify(next(reader, None) is None)
        meta["warnings"].append("No grants listed. Funding outcomes unknown.")
        meta.update(returned=0, paging_complete=True, rounds=[])
        return []
    records = list(reader)
    verify(len(records) == meta["total"])
    coverage_year = int(meta["coverage_end"][:4])
    indices = Counter(cells[0].strip() for cells in records if cells)
    rounds, results = set(), []
    skipped, missing = [], []
    unresolved_project = False
    for pos, cells in enumerate(records, 1):
        key = cells[0].strip() if cells else ""
        if len(cells) != len(FIELDS) or not key.isdecimal() or indices[key] != 1:
            skipped.append(f"{key or 'unknown'} (record {pos})")
            continue
        row = dict(zip(FIELDS, (v.strip() for v in cells)))
        period = row["grant_round"]
        if (not valid_round(period) or int(period[:4]) >= coverage_year
                or not all(row[k] for k in ("grant", "group", "organisation_recipient"))):
            skipped.append(key)
            continue
        rounds.add(period)
        if not row["project"]:
            row["project"] = None
            missing.append(key)
        if args.round and args.round != period:
            continue
        if args.recipient and args.recipient not in search_key(row["organisation_recipient"]):
            continue
        if args.grant and args.grant not in search_key(row["grant"]):
            continue
        if args.abn and args.abn != "".join(row["abn"].split()):
            continue
        # Warn about all blanks, but only a candidate can hide a match.
        if args.project and row["project"] is None:
            unresolved_project = True
            continue
        if args.project and args.project not in search_key(row["project"]):
            continue
        del row["grant_list"]
        for field in ("amount_approved", "abn"):
            row[field] = row[field] or None
        results.append(row)
    meta.update(returned=len(results), paging_complete=True, rounds=sorted(rounds),
                partial=bool(skipped or missing), skipped_count=len(skipped), skipped=skipped)
    if missing:
        meta["warnings"].append(f"Unknown projects ({len(missing)}) at grant indices " + ", ".join(missing))
    if skipped:
        meta["warnings"].append(f"Skipped invalid grants ({len(skipped)}) at indices " + ", ".join(skipped))
    if not results and (skipped or unresolved_project):
        raise Inconclusive("No verified matches. " + meta["warnings"][-1])
    last_year = int(max(rounds)[:4]) + 1
    if skipped and last_year < coverage_year:
        meta["warnings"].append("Latest round unverified after skips.")
    else:
        verify(last_year == coverage_year)
    if args.round and args.round not in rounds:
        raise Invalid("Round unavailable. Published rounds include " + ", ".join(sorted(rounds)))
    return results


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--round", help="funding round, e.g. 2024-25 or 2024/2025")
    parser.add_argument("--grant", help="substring of the grant programme name")
    parser.add_argument("--recipient", help="substring of the published recipient name")
    parser.add_argument("--project", help="substring of the project description")
    parser.add_argument("--abn", help="exact published 11-digit ABN, spaces optional")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if not any((args.round, args.recipient, args.grant, args.project, args.abn)):
            raise Invalid("Choose --round, --grant, --recipient, --project or --abn")
        if args.round is not None:
            args.round = parse_round(args.round)
        if args.abn is not None:
            args.abn = "".join(args.abn.split())
            if not re.fullmatch("[0-9]{11}", args.abn):
                raise Invalid("Use an 11-digit ABN")
        for field in ("recipient", "grant", "project"):
            value = getattr(args, field)
            if value is not None:
                if not search_key(value):
                    raise Invalid("Use non-blank search text")
                setattr(args, field, search_key(value))
        catalogue = fetch_json(URL, timeout=10, allowed_hosts={HOST}, max_bytes=200_000)
        meta = metadata(catalogue, today or datetime.now(timezone(timedelta(hours=10))).date())
        url = DOWNLOAD
        blob = checked_bytes(url, timeout=20, allowed_hosts={HOST}, max_bytes=12_000_000)
        results = select(blob.decode("utf-8"), meta, args)
        meta["retrieved_at"] = provenance(URL, OWNER)["retrieved_at"]
        return result_envelope(results, meta)
    except Inconclusive as exc:
        return error_envelope(6, str(exc), meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, csv.Error):
        code, message = 6, "Cannot verify the grant register, coverage, columns or record count"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], data["meta"]["source_url"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{licence}\n{source_url}\nUpdated {latest_data} | covers to {coverage_end} | "
              "update due {update_due} | retrieved {retrieved_at}".format(**meta))
        print("Returned {returned} of {total} published rows (export count verified)".format(**meta))
        print(*meta["warnings"], sep="\n")
        for row in data["results"]:
            print("\n#{index} | {grant_round} | {group} | {grant}".format(**row))
            print(row["organisation_recipient"], "| ABN", row["abn"] or "unknown")
            print(row["project"] or "Project unknown", "| Approved AUD", row["amount_approved"] or "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
