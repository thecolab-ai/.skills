#!/usr/bin/env python3
"""Find Queensland Police mobile speed camera or trailer site records."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "QLD Police"
HOST = "queensland.opendatasoft.com"
BASE = f"https://{HOST}/api/explore/v2.1/catalog/datasets/"
DATASETS = {"mobile": "active-mobile-speed-camera-sites", "trailer": "active-mobile-speed-camera-trailer-sites"}
SCOPE = ("OpenDataSoft snapshot only. Site status is a source label. "
         "Site observation dates and live deployments unknown. Other portal copies can differ.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("register", choices=DATASETS)
    parser.add_argument("--search", help="substring of the published road and locality")
    parser.add_argument("--code", help="exact site number or trailer code")
    parser.add_argument("--label", choices=("Active", "Parked"))
    parser.add_argument("--limit", type=int, default=20, help="1–5000")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 5000 or any(v is not None and not v.strip() for v in (args.search, args.code)):
        raise InputError("use nonblank filters and a limit of 1–5000")
    return args


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("invalid site field")
    return value.strip()


def record(item, register):
    if register == "mobile":
        if type(item["site_number"]) is not int or item["site_number"] < 1:
            raise ValueError("invalid site number")
        row = dict(code=str(item["site_number"]), place=text(item["primary_descriptor"]),
                   site_type=text(item["site_type"]), label=text(item["site_status"]))
    else:
        row = dict(code=text(item["site_code"]), place=text(item["location_name"]),
                   site_type=None, label=text(item["status_description"]))
    if row["label"] not in ("Active", "Parked"):
        raise ValueError("unrecognised site status")
    return row


def matches(row, args):
    return ((not args.search or args.search.strip().casefold() in row["place"].casefold())
            and (not args.code or args.code.strip().casefold() == row["code"].casefold())
            and (not args.label or args.label == row["label"]))


def lookup(args, url, meta):
    opts = dict(allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
    catalogue = nzfetch.fetch_json(url, **opts)
    info = catalogue["metas"]["default"]
    if (catalogue["dataset_id"] != DATASETS[args.register] or info["publisher"] != OWNER
            or info["license"] != "CC BY 4.0" or info["update_frequency"] != "QUARTERLY"):
        raise ValueError("unexpected register, licence or cadence")
    processed = datetime.fromisoformat(text(info["data_processed"]).replace("Z", "+00:00"))
    if processed.tzinfo is None:
        raise ValueError("missing processing offset")
    age = datetime.now(timezone.utc) - processed
    if age < -timedelta(minutes=5):
        raise ValueError("future processing time")
    note = SCOPE
    if age > timedelta(days=92):
        note = "Possibly stale. Snapshot processed over 92 days ago. " + note
    meta.update(latest_data=processed.astimezone(timezone.utc).isoformat(), register=args.register, scope=note)
    data = nzfetch.fetch_json(url + "/exports/json", **opts)
    if (not isinstance(data, list) or not data or type(info["records_count"]) is not int
            or len(data) != info["records_count"]):
        raise ValueError("empty or incomplete camera export")
    rows = [record(r, args.register) for r in data]
    if len({r["code"].casefold() for r in rows}) != len(rows):
        raise ValueError("duplicate camera site code")
    found = sorted((r for r in rows if matches(r, args)), key=lambda r: r["code"])
    meta.update(provenance(url, OWNER, licence="CC BY 4.0"), source_count=len(data), paging_complete=True,
                total_matches=len(found), returned=min(args.limit, len(found)), truncated=args.limit < len(found))
    if not found:
        raise InputError("No matching site in this snapshot. " + note)
    return result_envelope(found[:args.limit], meta)


def display(result):
    m = result["meta"]
    print(f"{OWNER} · CC BY 4.0 · {m['source_url']}")
    print(f"{m['register']} snapshot processed {m['latest_data']} · retrieved {m['retrieved_at']}")
    print(f"{m['returned']} of {m['total_matches']} matches. Full export read. {m['scope']}")
    for r in result["results"]:
        print(f"{r['code']} · {r['place']} · {r['label']}" + (f" · {r['site_type']}" if r["site_type"] else ""))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    meta = provenance(BASE + DATASETS.get(argv[0], "") if argv else BASE, OWNER)
    retry = None
    try:
        args = arguments(argv)
        url = BASE + DATASETS[args.register]
        meta = provenance(url, OWNER)
        result = lookup(args, url, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        message, retry = f"QLD site register request failed: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError) as exc:
        code, message = 6, f"invalid QLD site register response: {exc}"
    else:
        if "--json" in argv:
            print(json.dumps(result, ensure_ascii=False))
        else:
            display(result)
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
