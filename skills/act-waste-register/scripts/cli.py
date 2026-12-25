#!/usr/bin/env python3
"""Read ACT NoWaste records together with associated waste categories."""
import html
import unicodedata
import argparse
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import time

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
ROOT = f"https://{HOST}/resource/"
REGISTER = ROOT + "fdzw-rncp.json"
CATEGORIES = ROOT + "suvi-r8vx.json"
IDENTITY = ("type", "license_reg", "entity_name", "trading_name")
TYPES = {"facility": "Licence", "transporter": "Registration"}
OWNER = "Access Canberra"
LICENCE = "CC BY 4.0"
NOTICE = ("Snapshot only. Missing or blank categories are unknown. Current licence status, "
          "material acceptance and public access unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fetch(url):
    return empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=2000000, same_page=True))


def snapshot(base, field, limit):
    total, = fetch(base + "?$select=count(*),max(:updated_at)")
    time.sleep(1)
    data = fetch(base + f"?$select={','.join(IDENTITY)},{field},:updated_at&$limit={limit+1}")
    if not isinstance(data, list) or len(data) > limit or int(total["count"]) != len(data):
        raise ValueError(f"Incomplete snapshot for {field}")
    stamp = total.get("max_updated_at")
    if not data and stamp is None:
        return [], None
    if not stamp or any(r[":updated_at"] != stamp for r in data):
        raise ValueError(f"Inconsistent snapshot for {field}")
    updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if updated.tzinfo is None:
        raise ValueError("Missing source time zone")
    return data, updated


def join(register, categories, today):
    entries = {}
    for item in register:
        code = item["license_reg"]
        if code in entries or not re.fullmatch(r"[LR][0-9]{4}", code):
            raise ValueError("Repeated or invalid register number")
        if item["type"] != ("Licence" if code.startswith("L") else "Registration"):
            raise ValueError("Unknown register type")
        if not item["entity_name"].strip() or ("trading_name" in item and not item["trading_name"].strip()):
            raise ValueError("Blank business name")
        expiry = datetime.strptime(item["license_reg_expiry_date"], "%Y-%m-%dT00:00:00.000").date()
        entries[code] = {k: item.get(k) for k in IDENTITY}
        entries[code].update(expiry=expiry.isoformat(), past_expiry_date=expiry < today,
                             categories=[], blank_category_rows=0)
    for item in categories:
        entry = entries[item["license_reg"]]
        if any(entry[k] != item.get(k) for k in IDENTITY):
            raise ValueError("Different business or type for category row")
        label = item.get("associated_waste_category")
        if label is None:
            entry["blank_category_rows"] += 1
            continue
        if not label.strip() or label in entry["categories"]:
            raise ValueError("Missing or repeated category")
        entry["categories"].append(label)
    for entry in entries.values():
        entry["categories"] = sorted(entry["categories"]) or None
    return list(entries.values())


def folded(value):
    return " ".join((value or "").split()).casefold()


def lookup(args, meta):
    term = folded(args.number) if args.number else plain(args.name or args.category)
    if not term or (args.number and not re.fullmatch(r"[lr][0-9]{4}", term)):
        raise InputError("Supply a name, category fragment or exact L/R number")
    register, register_stamp = snapshot(REGISTER, "license_reg_expiry_date", 500)
    if not register:  # The portal has served this table with no rows at all while it was refreshed.
        raise ValueError("The register is empty, which does not confirm that nothing is listed")
    time.sleep(1)
    categories, category_stamp = snapshot(CATEGORIES, "associated_waste_category", 5000)
    if args.category and not categories:
        raise ValueError("The category table is empty, so no category can be searched")
    zone = ZoneInfo("Australia/Sydney")
    now = datetime.now(zone)
    stamps = [stamp for stamp in (register_stamp, category_stamp) if stamp is not None]
    dates = [stamp.astimezone(zone).date() for stamp in stamps]
    if len(set(dates)) > 1 or any(stamp > now for stamp in stamps):
        raise ValueError("Different publication days or future updates")
    stale = bool((now.date() - dates[0]).days > 14)
    entries = join(register, categories, now.date())
    matches = []
    for row in entries:
        if args.kind and row["type"] != TYPES[args.kind]:
            continue
        if args.number and term != folded(row["license_reg"]):
            continue
        if args.name and not any(term in plain(row[k]) for k in ("entity_name", "trading_name")):
            continue
        if args.category:
            row["categories"] = [c for c in row["categories"] or [] if term in plain(c)]
            if not row["categories"]:
                continue
        matches.append(row)
    meta.update(retrieved_at=now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                register_updated=register_stamp.isoformat(),
                categories_updated=category_stamp.isoformat() if category_stamp else None,
                timezone=zone.key, local_date=now.date().isoformat(), stale=stale, total=len(entries),
                category_rows=len(categories), matching_categories_only=bool(args.category),
                without_categories=len(entries) - len({c["license_reg"] for c in categories}),
                blank_category_rows=sum(r["blank_category_rows"] for r in entries),
                matched=len(matches), paging_complete=True,
                notice=("Overdue fortnightly snapshot. " if stale else "") + NOTICE)
    if not categories:
        meta["notice"] += " No category rows listed. Waste categories are unknown."
    if not matches:
        raise InputError("No matching published rows. Some records lack categories or trading names.")
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--name", help="entity or trading name fragment")
    group.add_argument("--number", help="exact register number")
    group.add_argument("--category", help="waste category fragment")
    parser.add_argument("--kind", choices=TYPES)
    parser.add_argument("--json", action="store_true")
    meta = provenance(REGISTER, OWNER, licence=LICENCE)
    meta["categories_url"] = CATEGORIES
    try:
        payload = lookup(parser.parse_args(argv), meta)
    except ZoneInfoNotFoundError:
        payload = error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        payload = error_envelope(6, f"Cannot verify waste snapshots: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(meta["notice"])
        print(f"{meta['matched']}/{meta['total']} records | {meta['without_categories']} lack category rows")
        print(meta["blank_category_rows"], "blank category rows in the source")
        print(f"{OWNER} · {LICENCE} · retrieved {meta['retrieved_at']}")
        print(REGISTER, meta["register_updated"])
        print(CATEGORIES, meta["categories_updated"])
        if meta["matching_categories_only"]:
            print("Only matching categories shown")
        for r in payload["results"]:
            print(r["type"], r["license_reg"], r["entity_name"], "| trading as", r["trading_name"] or "unknown")
            print("Expiry (ACT)", r["expiry"], "· past listed date" if r["past_expiry_date"] else "")
            if r["blank_category_rows"]:
                print("Incomplete categories, blank rows", r["blank_category_rows"])
            print(*(r["categories"] or ["Categories unknown"]), sep="\n")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
