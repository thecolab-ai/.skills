#!/usr/bin/env python3
"""Read Australian Energy Regulator generic plan data for one retailer."""
import argparse
import html
import json
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, unquote, urlsplit
from datetime import datetime, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://cdr.energymadeeasy.gov.au/"
PUBLISHER = "Australian Energy Regulator (AER)"
LICENCE = "CC BY 4.0 for AER-owned material only. Third-party rights may apply."
SIZE = 750
MAX_PAGES = 10
ID = re.compile(r"[A-Za-z0-9_-]{1,100}@(EME|VEC)")
FUELS = ("GAS", "ELECTRICITY")
NOTICE = "Generic plan data only. Check distributor, meter, dates and eligibility terms before quoting a plan."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def same_request(url, final):
    # Query order, equivalent escaping and a closing slash can change on redirect.
    def parts(value):
        u = urlsplit(value)
        return (u.scheme, u.netloc.lower(), unquote(u.path, errors="strict").removesuffix("/"),
                sorted(parse_qsl(u.query, keep_blank_values=True, errors="strict")))

    return isinstance(final, str) and parts(url) == parts(final)


def fetch(url, version):
    body, _, final = nzfetch.fetch_bytes(
        url, accept="application/json", headers={"x-v": version, "x-min-v": version}, timeout=15,
        allowed_hosts={"cdr.energymadeeasy.gov.au"}, max_bytes=8_000_000)
    if not same_request(url, final):
        raise ValueError("AER redirect changed the request")
    reply = json.loads(body)
    if not isinstance(reply, dict) or not isinstance(reply.get("data"), dict) or reply.get("errors") or "error" in reply:
        raise ValueError("Missing or incomplete AER response")
    return reply


def instant(value):
    if not isinstance(value, str):
        raise ValueError("Missing plan date")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Expected timezone offset in plan date")
    return parsed


def validate(plan, retailer, now):
    fields = ("brand", "brandName", "displayName", "planId", "type", "customerType", "fuelType")
    if not isinstance(plan, dict) or any(not isinstance(plan.get(k), str) or not plan[k].strip() for k in fields):
        raise ValueError("Missing plan summary fields")
    if plan["brand"].strip().lower() != retailer or not ID.fullmatch(plan["planId"]) or plan["fuelType"] not in FUELS:
        raise ValueError("Unexpected retailer, plan ID or fuel")
    if instant(plan.get("lastUpdated")) > now:
        raise ValueError("Future update in current response")
    start = instant(plan.get("effectiveFrom"))
    end = instant(plan["effectiveTo"]) if plan.get("effectiveTo") is not None else None
    if end is not None and end < start:
        raise ValueError("Plan ends before its start")
    if end is not None and end <= now:
        return "expired"
    if start > now:
        return "not_yet_effective"
    geo = plan.get("geography")
    if not isinstance(geo, dict):
        raise ValueError("Missing plan geography")
    for key in ("includedPostcodes", "excludedPostcodes", "distributors"):
        values = geo.get(key, [])
        if not isinstance(values, list) or not all(isinstance(v, str) and v.strip() for v in values):
            raise ValueError("Invalid plan geography")
        if key != "distributors" and any(not re.fullmatch("[0-9]{4}", v) for v in values):
            raise ValueError("Invalid postcode in plan geography")
    if not geo.get("includedPostcodes") or not geo.get("distributors"):
        raise ValueError("Missing explicit postcode or distributor coverage")


class PageOverlap(ValueError):
    """The same ID appeared on two different pages."""

    def __init__(self, total):
        super().__init__("Duplicate plan ID across pages")
        self.total = total


def search(url, args, now):
    try:
        return scan(url, args, now, SIZE)
    except PageOverlap as overlap:
        expected = overlap.total
    # Discard the whole scan. A repeated row may have displaced a different plan.
    rows, info = scan(url, args, now, 700, expected)
    info["rescanned"] = True
    return rows, info


def scan(url, args, now, size, total=None):
    matches = []
    skipped = {"expired": 0, "not_yet_effective": 0}
    invalid = []
    scanned = 0
    seen = {}
    term = plain(args.query)
    for page in range(1, MAX_PAGES + 1):
        page_url = f"{url}&page={page}&page-size={size}"
        reply = fetch(page_url, "1")
        meta = reply.get("meta")
        if not isinstance(meta, dict) or any(type(meta.get(k)) is not int for k in ("totalRecords", "totalPages")):
            raise ValueError("Missing AER page counts")
        count, pages = meta["totalRecords"], meta["totalPages"]
        if count < 0 or pages != (count + size - 1) // size or (total is not None and count != total):
            raise ValueError("Inconsistent plan page totals")
        if count > 5000 or pages > MAX_PAGES:
            raise ValueError("Retailer exceeds 5,000-plan scan limit. Coverage unknown.")
        total = count
        rows = reply["data"].get("plans")
        links = reply.get("links")
        if (not isinstance(rows, list) or len(rows) != min(size, total - scanned)
                or not isinstance(links, dict) or not same_request(page_url, links.get("self"))
                or bool(links.get("next")) != (page < pages)
                or (page < pages and not same_request(f"{url}&page={page + 1}&page-size={size}", links["next"]))):
            raise ValueError("Incomplete or unexpected plan page")
        if not count and (set(reply) != {"data", "meta", "links"} or set(links) != {"self"}
                          or set(meta) != {"totalRecords", "totalPages"} or set(reply["data"]) != {"plans"}):
            raise ValueError("Unrecognised empty plan response")
        for plan in rows:
            scanned += 1
            pid = plan.get("planId") if isinstance(plan, dict) else None
            label = f"row {scanned}"
            if isinstance(pid, str) and pid.strip():
                label += f" ({pid})"
                # A repeated ID may indicate a repeated page or a missing plan.
                if pid in seen:
                    if seen[pid] == page:
                        raise ValueError("Duplicate plan ID on the same page")
                    raise PageOverlap(total)
                seen[pid] = page
            elif isinstance(plan, dict) and isinstance(plan.get("displayName"), str):
                label += f" ({plan['displayName']})"
            try:
                reason = validate(plan, args.retailer, now)
                if plan["fuelType"] != args.fuel:
                    raise ValueError("Wrong fuel in plan list")
            except (ValueError, OverflowError) as exc:
                invalid.append(f"{label}: {exc}")
                continue
            if reason:
                skipped[reason] += 1
                continue
            geo = plan["geography"]
            if args.postcode in geo["includedPostcodes"] and args.postcode not in geo.get("excludedPostcodes", []):
                if term and not any(term in plain(value) for value in (plan["displayName"], *geo["distributors"])):
                    continue
                row = {key: value for key, value in plan.items() if key != "geography"}
                row.update(postcode=args.postcode, distributors=geo["distributors"])
                matches.append(row)
        if page >= pages:
            break
    if total and not matches:
        if invalid:
            raise ValueError(f"No verified match. Skipped {len(invalid)}: " + "; ".join(invalid))
        target = args.postcode + (f" and {args.query!r}" if term else "")
        raise InputError(f"No explicit match for {target} in {total} {args.retailer} {args.fuel} plans. "
                         f"Skipped {skipped['expired']} expired and {skipped['not_yet_effective']} "
                         "not yet effective. Availability unknown.")
    return matches, {"pages": pages, "page_size": size, "scanned": scanned, "postcode": args.postcode,
                     "query": args.query, "partial": bool(invalid), "skipped_count": len(invalid),
                     "skipped": invalid, **skipped}


def entries(value, label):
    if not isinstance(value, list) or not value or not all(isinstance(v, dict) and v for v in value):
        raise ValueError(f"Missing or invalid {label} entries")
    return value


def check_amount(value):
    if not isinstance(value, str) or not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value):
        raise ValueError("Missing or invalid tariff amount")


def check_window(window, *, require_days):
    if any(not isinstance(window.get(key), str) or not window[key].strip() for key in ("startTime", "endTime")):
        raise ValueError("Missing tariff time window")
    if require_days:
        days = window.get("days")
        if not isinstance(days, list) or not days or not all(isinstance(d, str) and d.strip() for d in days):
            raise ValueError("Missing tariff days")


def detail(url, args, now):
    plan = fetch(url, "3")["data"]
    if validate(plan, args.retailer, now):
        raise ValueError("Plan is outside its effective period")
    if plan["planId"] != args.plan_id:
        raise ValueError("Returned plan ID does not match request")
    contract = plan.get(plan["fuelType"].lower() + "Contract")
    if not isinstance(contract, dict):
        raise ValueError("Missing plan contract")
    zone = contract.get("timeZone")
    if zone is not None and not isinstance(zone, str):
        raise ValueError("Invalid tariff time zone")
    if not zone or not zone.strip():
        zone = None
    periods = contract.get("tariffPeriod")
    if not isinstance(periods, list) or not periods:
        raise ValueError("No tariff periods in plan contract")
    for period in periods:
        if not isinstance(period, dict) or not isinstance(period.get("rateBlockUType"), str):
            raise ValueError("Missing tariff type")
        kind = period["rateBlockUType"]
        block = period.get(kind)
        if not isinstance(block, (dict, list)) or not block:
            raise ValueError("Missing tariff block")
        if kind in ("singleRate", "timeOfUseRates"):
            bands = entries([block] if kind == "singleRate" else block, kind)
            for band in bands:
                for rate in entries(band.get("rates"), "usage rate"):
                    check_amount(rate.get("unitPrice"))
                if kind == "timeOfUseRates":
                    for window in entries(band.get("timeOfUse"), "time of use"):
                        check_window(window, require_days=True)
        elif kind == "demandCharges":
            for charge in entries(block, kind):
                check_amount(charge.get("amount"))
                check_window(charge, require_days=False)
    return [plan], {"pages": 1, "scanned": 1, "tariff_time_zone": zone}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    listing = sub.add_parser("search", help="plans explicitly listing a postcode", allow_abbrev=False)
    single = sub.add_parser("detail", help="contract and tariff data for a plan ID", allow_abbrev=False)
    for command in (listing, single):
        command.add_argument("retailer", type=str.lower, help="retailer URI slug from AER, e.g. agl")
        command.add_argument("--json", action="store_true")
    listing.add_argument("fuel", type=str.upper, choices=FUELS)
    listing.add_argument("postcode", help="four digits including leading zeros")
    listing.add_argument("--query", help="text in the plan name or a listed distributor")
    single.add_argument("plan_id", help="exact plan ID from search including @EME or @VEC")
    url = ROOT

    def fail(code, message, retry=None):
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, PUBLISHER, licence=LICENCE), retry_after=retry)))
        else:
            print(f"au-energy-plans: {message} ({url})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        if not re.fullmatch("[a-z0-9][a-z0-9_-]{0,62}", args.retailer):
            raise InputError("Expected a retailer URI slug")
        url = ROOT + args.retailer + "/cds-au/v1/energy/plans"
        now = datetime.now(timezone.utc)
        if args.command == "search":
            if not re.fullmatch("[0-9]{4}", args.postcode):
                raise InputError("Use a four-digit postcode")
            if args.query is not None and not any(c.isalnum() for c in plain(args.query)):
                raise InputError("Supply a plan name or distributor")
            url += "?fuelType=" + args.fuel + "&effective=CURRENT"
            rows, info = search(url, args, now)
        else:
            if not ID.fullmatch(args.plan_id):
                raise InputError("Expected a full plan ID from search")
            url += "/" + args.plan_id
            rows, info = detail(url, args, now)
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.UnexpectedReply as exc:
        return fail(6, f"Invalid AER reply: {exc}")
    except nzfetch.FetchError as exc:
        if exc.status in (400, 404):
            return fail(2, f"HTTP {exc.status}: check retailer and current plan ID")
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return fail(6, f"Invalid AER data: {exc}")

    latest = max((r["lastUpdated"] for r in rows), key=instant, default=None)
    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=latest)
    meta.update(info, returned=len(rows), complete=not info.get("partial"), notice=NOTICE)
    if info.get("rescanned"):
        meta["notice"] += " Repeated plan ID across pages. Showing a fresh scan with different page boundaries."
    if info.get("partial"):
        meta["notice"] += f" Partial results. Skipped {info['skipped_count']} invalid plans."
    if not rows:
        meta["notice"] = "No plans listed for this retailer URI and fuel. Check the retailer slug. Availability unknown. " + NOTICE
    if args.command == "detail" and info["tariff_time_zone"] is None:
        meta["notice"] += " Contract time zone unknown. Do not infer the time zone for tariff windows."
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"AER: {len(rows)} of {info['scanned']} plans, {info['pages']} page(s) scanned")
        for issue in info.get("skipped", []):
            print("Skipped", issue)
        if args.command == "search":
            print(f"Skipped across all postcodes: {info['expired']} expired, "
                  f"{info['not_yet_effective']} not yet effective")
        print(meta["notice"])
        for r in rows:
            if args.command == "detail":
                print(json.dumps(r, indent=2, ensure_ascii=False))
            else:
                print(f"{r['planId']} | {r['displayName']} | {r['customerType']} | {r['type']} | "
                      f"{', '.join(r['distributors'])} | updated {r['lastUpdated']}")
        print(f"Retrieved {meta['retrieved_at']} from {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
