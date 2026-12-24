#!/usr/bin/env python3
"""Read first-of-month ACT vehicle registration totals from Access Canberra."""
import html
import unicodedata
import argparse
import json
import re
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.data.act.gov.au"
DATASET = "x4hp-vihn"
SOURCE = f"https://{HOST}/Transport/Total-vehicles-registered-in-the-ACT/{DATASET}"
OWNER = "Access Canberra, ACT Government"
NOTE = ("ACT first-day fleet snapshot including trailers unless filtered. Fuel labels are distinct. "
        "Blank or omitted power is unspecified. Unlisted combinations are unknown. "
        "Trailer classifications changed in May 2023 and May 2024.")


class Invalid(ValueError):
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


def parse(view, data, today):
    if (view["id"] != DATASET or view["licenseId"] != "CC_40_BY" or view["attribution"] != "Access Canberra"
            or type(view["rowsUpdatedAt"]) is not int):
        raise ValueError("unexpected register metadata")
    updated = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    if not isinstance(data, list) or len(data) >= 10000 or not all(isinstance(r, dict) for r in data):
        raise ValueError("empty or truncated register")
    stats = {c["fieldName"]: c["cachedContents"] for c in view["columns"]}
    for key in ("date", "vehicle_body_type", "motive_power", "count"):
        if (int(stats[key]["count"]) != len(data)
                or int(stats[key]["non_null"]) != sum(r.get(key) is not None for r in data)):
            raise ValueError(f"incomplete {key} column")
    values = {}
    for row in data:
        month = datetime.strptime(row["date"], "%Y-%m-01T00:00:00.000").date()
        kind, power = row["vehicle_body_type"], row.get("motive_power")
        if (not isinstance(kind, str) or not kind.strip() or (power is not None and not isinstance(power, str))
                or not re.fullmatch("[0-9]+", row["count"])):
            raise ValueError("invalid type, power or count")
        key = (month, kind.strip(), (power or "").strip() or None)
        if key in values:
            raise ValueError("duplicate registration group")
        values[key] = int(row["count"])
    if not data:
        if stats["date"].get("largest") or updated.date() > today:
            raise ValueError("Future or inconsistent empty register")
        return values, None, updated.isoformat()
    latest = max(k[0] for k in values)
    if (latest.isoformat() + "T00:00:00.000" != stats["date"]["largest"]
            or latest > today or updated.date() > today):
        raise ValueError(f"future or inconsistent monthly register ending {latest}")
    return values, latest, updated.isoformat()


def lookup(args):
    if args.month is not None and not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", args.month):
        raise Invalid("month must be YYYY-MM")
    if any(v is not None and not plain(v) for v in (args.type, args.fuel)):
        raise Invalid("blank filters are invalid")
    opts = dict(allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
    view = nzfetch.fetch_json(f"https://{HOST}/api/views/{DATASET}.json", **opts, same_page=True)
    time.sleep(1)  # ACT portal crawl delay
    data = nzfetch.fetch_json(f"https://{HOST}/resource/{DATASET}.json?$limit=10000&$order=:id", **opts, same_page=True)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    values, latest, updated = parse(view, data, today)
    stale = (latest is not None and (today - latest).days > 62) or (today - date.fromisoformat(updated[:10])).days > 63
    snapshot = date.fromisoformat(args.month + "-01") if args.month else latest
    results = []
    for (day, kind, power), count in values.items():
        if day != snapshot or (args.type and plain(args.type) != plain(kind)):
            continue
        if args.fuel and (not power or plain(args.fuel) != plain(power)):
            continue
        results.append(dict(vehicle_body_type=kind, motive_power=power, vehicles=count))
    if values and not results:
        raise Invalid("no published group for those filters, check month and exact labels")
    results.sort(key=lambda r: (r["vehicle_body_type"], r["motive_power"] or ""))
    meta = provenance(SOURCE, OWNER, licence="CC BY 4.0", latest_data=latest.isoformat() if latest else None)
    meta.update(snapshot=snapshot.isoformat() if snapshot else None, source_updated=updated, source_rows=len(data), paging_complete=True,
                groups=len(results), matching_vehicles=sum(r["vehicles"] for r in results) if values else None, note=("Monthly register is over 62 days old. " if stale else "") + NOTE)
    if not values:
        meta["note"] += " No registration groups listed. Fleet totals are unknown."
    return result_envelope(results, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest published")
    parser.add_argument("--type", help="exact vehicle body type")
    parser.add_argument("--fuel", help="exact motive power")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        data = lookup(parser.parse_args(argv))
        if "--json" in argv:
            print(json.dumps(data, ensure_ascii=False))
        else:
            meta = data["meta"]
            print(OWNER, "|", meta["snapshot"], "|", meta["matching_vehicles"], "registered vehicles |",
                  meta["groups"], "matching groups, all pages")
            print(meta["note"])
            for r in data["results"]:
                print(r["vehicle_body_type"], r["motive_power"] or "unspecified", r["vehicles"], sep=" | ")
            print(SOURCE, "| CC BY 4.0 | updated", meta["source_updated"], "| retrieved", meta["retrieved_at"])
        return 0
    except Invalid as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "missing Australia/Sydney time zone"
    except nzfetch.FetchError as exc:
        code, message, retry = 4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, OverflowError, OSError) as exc:
        code, message = 6, f"cannot verify ACT register: {exc}"
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(SOURCE, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
