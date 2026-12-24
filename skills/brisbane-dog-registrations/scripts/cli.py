#!/usr/bin/env python3
"""Count Brisbane City Council dog registrations in its animal permits snapshot."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "data.brisbane.qld.gov.au"
DATASET = "current-animal-related-permits"
URL = f"https://{HOST}/explore/dataset/{DATASET}/"
API = f"https://{HOST}/api/explore/v2.1/catalog/datasets/{DATASET}"
FIELDS = ("permit_name", "permit_status", "breed", "suburb")
GROUP = ",".join(FIELDS)
EXPORT = API + "/exports/json?" + urlencode(
    {"select": GROUP + ",count(*) as permits", "group_by": GROUP})
OWNER = "Brisbane City Council"
AEST = timezone(timedelta(hours=10), "AEST")
NOTE = ("Current Dog Registration records only. Processing timestamp shown in Brisbane time (AEST). "
        "Exact census date and present numbers unknown. Missing labels cannot match filters.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def snapshot(catalogue, now):
    if catalogue["dataset_id"] != DATASET:
        raise ValueError("Unexpected dataset")
    source = catalogue["metas"]["default"]
    raw = source["data_processed"]
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                        r"(?:[.][0-9]+)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", raw):
        raise ValueError("Invalid snapshot timestamp")
    stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    total = source["records_count"]
    if not stamp.tzinfo or stamp > now or type(total) is not int or total < 1:
        raise ValueError("Invalid snapshot date or total")
    return stamp.astimezone(AEST), total


def registration_groups(rows, total):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Missing grouped permit export")
    seen, groups, skipped = set(), [], []
    counted = 0
    for pos, row in enumerate(rows, 1):
        try:
            count = row["permits"]
            if type(count) is not int or count < 1:
                raise ValueError("Invalid count")
            key = tuple(row[k] for k in FIELDS)
            for i, label in enumerate(key):
                if i >= 2 and label is None:
                    continue
                if not isinstance(label, str) or not label.strip() or "\ufffd" in label:
                    raise ValueError("Invalid label")
            if key in seen:
                raise ValueError("Repeated group")
            seen.add(key)
            counted += count
            if key[:2] == ("Dog Registration", "Current"):
                groups.append(row)
        except (ValueError, KeyError, TypeError) as exc:
            skipped.append({"group_position": pos, "reason": str(exc)})
    if counted > total or (not skipped and counted != total):
        raise ValueError("Permit counts do not reconcile with catalogue. Incomplete or changing export")
    if not groups:
        raise ValueError("No verifiable Current Dog Registration groups")
    return groups, skipped, counted


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--by", choices=("breed", "suburb"), default="breed")
    parser.add_argument("--breed", help="Exact breed, ignoring case")
    parser.add_argument("--suburb", help="Exact suburb, ignoring case")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        filters = {k: v.strip().casefold() for k, v in vars(args).items()
                   if k in ("breed", "suburb") and v is not None}
        if not all(filters.values()):
            raise Invalid("Supply non-blank breed and suburb filters")
        catalogue = nzfetch.fetch_json(API, allowed_hosts=[HOST], timeout=15, max_bytes=200_000)
        stamp, total = snapshot(catalogue, datetime.now(AEST))
        raw = nzfetch.fetch_json(EXPORT, allowed_hosts=[HOST], timeout=25, max_bytes=5_000_000)
        groups, skipped, counted = registration_groups(raw, total)
        unknown = {k: sum(g["permits"] for g in groups if g[k] is None) for k in ("breed", "suburb")}
        counts = Counter()
        for g in groups:
            if all(g[k] and g[k].strip().casefold() == v for k, v in filters.items()):
                counts[g[args.by]] += g["permits"]
        results = [{args.by: label, "registrations": n} for label, n in counts.most_common()]
        meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=stamp.isoformat())
        meta.update(by=args.by, filters=filters, permit_records=total, verified_permit_records=counted,
                    registrations=sum(g["permits"] for g in groups), matched=sum(counts.values()),
                    returned=len(results), unknown_labels=unknown, partial=bool(skipped or any(unknown.values())),
                    skipped=skipped, skipped_count=len(skipped), paging_complete=counted == total,
                    stale=datetime.now(AEST) - stamp > timedelta(days=90), note=NOTE)
        if not results:
            if skipped:
                return error_envelope(6, "No verified match in incomplete export", meta)
            return error_envelope(2, "No matching labelled registrations. Missing labels are unknown.", meta)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (TypeError, AttributeError, KeyError, ValueError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify animal permits: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", ""), file=sys.stderr)
    else:
        print(OWNER, URL, m["licence"], "retrieved", m["retrieved_at"])
        print("Processed", m["latest_data"], "STALE (over 90 days old)" if m["stale"] else "")
        print(m["note"])
        print(m["matched"], "of", m["registrations"], "verified registrations by", m["by"],
              "— groups", m["returned"], "— complete export", m["paging_complete"])
        if m["partial"]:
            print("Partial. Citywide unknown labels", m["unknown_labels"], "skipped groups",
                  m["skipped_count"], m["skipped"])
        for row in data["results"]:
            print(row[m["by"]] or "(unknown)", row["registrations"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
