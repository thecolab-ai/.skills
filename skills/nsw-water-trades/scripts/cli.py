#!/usr/bin/env python3
"""Read NSW regulated river water trading results by application month."""
import html, re, unicodedata
import argparse
from datetime import datetime, timedelta
from decimal import Decimal
import json
import math
from pathlib import Path
import sys
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

BASE = "https://waterinsights.waternsw.com.au/api/water-source/v2"
OWNER = "WaterNSW"
CREDIT = "© State of New South Wales through WaterNSW"
SYSTEMS = {
    11904: "New South Wales Murray Regulated River",
    11982: "Murrumbidgee Regulated River",
    11983: "Lachlan Regulated River",
    11984: "Macquarie and Cudgegong Regulated Rivers",
    11985: "Gwydir Regulated River",
    11986: "Lower Namoi Regulated River",
    12104: "Lower Darling Regulated River",
    12105: "Upper Namoi Regulated River",
    12801: "Hunter Regulated River",
    13802: "Paterson Regulated River",
    14681: "NSW Border Rivers Regulated River",
    15101: "Peel Regulated River",
    15324: "Richmond Regulated",
    15481: "Bega and Brogo Regulated Rivers",
    16801: "Belubula Regulated River",
}
NOTE = ("Commercial transfer applications by calendar month. VWAP in AUD per ML for allocations "
        "or per unit share for entitlements. Missing categories do not establish zero activity. "
        "Publication time, freshness and finality unknown.")


class Invalid(Exception):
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


def fetch(url):
    # fetch_bytes discards the status. Only a verified 204 can mean no listings.
    allowed = frozenset({"waterinsights.waternsw.com.au"})
    opener = build_opener(nzfetch._AllowlistRedirectHandler(allowed))
    request = Request(url, headers=nzfetch._browser_headers(url, "application/json,*/*"))
    try:
        with opener.open(request, timeout=16) as reply:
            final, expected = urlsplit(reply.geturl()), urlsplit(url)
            if (final.scheme != expected.scheme or final.netloc != expected.netloc or final.fragment
                    or final.path not in (expected.path, expected.path + "/")
                    or sorted(final.query.split("&")) != sorted(expected.query.split("&"))):
                raise ValueError("Redirected water trade response")
            body = nzfetch._read_response_limited(reply, 800_000)
            if reply.status == 204 and "Retry-After" in reply.headers:
                failure = nzfetch.UnexpectedReply("WaterInsights requested a retry on an empty response")
                failure.retry_after = reply.headers["Retry-After"]
                raise failure
            if reply.status == 204 and not body:
                return None
            if reply.status != 200:
                raise ValueError("Unexpected trade response status")
            body = nzfetch._decompress(body, reply.headers.get("Content-Encoding"), 800_000)
            text = body.decode("utf-8")
            if nzfetch._looks_like_challenge(text, reply.headers.get("Content-Type", ""), expected_json=True):
                raise nzfetch.Blocked("WaterInsights refused the request")
    except HTTPError as exc:
        error = nzfetch.RateLimited if exc.code == 429 else (
            nzfetch.Blocked if exc.code in (403, 406, 451) else nzfetch.FetchError)
        failure = error(f"HTTP {exc.code} from WaterInsights")
        failure.retry_after = exc.headers.get("Retry-After") if exc.headers else None
        raise failure from exc
    except (OSError, HTTPException) as exc:
        raise nzfetch.FetchError(str(exc)) from exc
    data = json.loads(text)
    if (not isinstance(data, dict) or set(data) != {"water_sources"}
            or not isinstance(data["water_sources"], list) or not data["water_sources"]):
        raise ValueError("Missing or paged water sources")
    system, = data["water_sources"]
    if not isinstance(system, dict):
        raise ValueError("Missing water source")
    return system


def resolve(term):
    name_part = " ".join(plain(term).replace("&", " and ").split())
    matches = [i for i, name in SYSTEMS.items() if name_part in plain(name) or term == str(i)]
    if len(matches) != 1:
        names = ", ".join(SYSTEMS[i] for i in matches or SYSTEMS)
        raise Invalid(f"Use one regulated water source. Options include {names}")
    return matches[0]


def number(value):
    return type(value) in (float, int) and math.isfinite(value) and value > 0


def market_row(item, market, category, month):
    allocation = market == "Allocation"
    known = {"id", "date", "trading_zone", "valid_trades", "average_price", "volume", "volume_unit",
             "shares", "zero_dollar_trades", "zero_dollar_volume", "irrigation_trades", "irrigation_volume"}
    if not isinstance(item, dict) or set(item) - known:
        raise ValueError("Unexpected trade fields or units")
    zone = item.get("trading_zone")
    if zone is not None and (not isinstance(zone, str) or not zone.strip()):
        raise ValueError("Unexpected trading zone")
    if allocation:
        if item["volume_unit"] != "ML" or "shares" in item:
            raise ValueError("Unexpected allocation units")
        amount = item["volume"]
    else:
        if "volume" in item or "volume_unit" in item:
            raise ValueError("Unexpected entitlement units")
        amount = item["shares"]
    count, cents = item["valid_trades"], item["average_price"]
    if count in (None, 0) and amount in (None, 0) and cents in (None, 0):
        if any(type(x) is bool for x in (count, amount, cents)):
            raise ValueError("Invalid commercial data")
        price = None
    elif type(count) is int and count > 0 and number(amount) and number(cents):
        price = format(Decimal(str(cents)) / 100, "f")
    else:
        raise ValueError("Inconsistent commercial data")
    row = dict(month=month, trading_zone=zone, market=market, category=category,
               commercial_trades=count, commercial_quantity=amount,
               quantity_unit="ML" if allocation else "shares", vwap_aud=price,
               price_unit="AUD/ML" if allocation else "AUD/share")
    for key in ("zero_dollar_trades", "zero_dollar_volume", "irrigation_trades", "irrigation_volume"):
        if key in item:
            value = item[key]
            if value is not None and (type(value) not in (int, float)
                                      or (type(value) is float and not math.isfinite(value))
                                      or value < 0 or (key.endswith("trades") and type(value) is not int)):
                # These figures are independent of commercial quantity and price.
                row.setdefault("invalid_fields", []).append(key)
                value = None
            row[key] = value
    return row


def parse(system, source, month, empty=None, skipped=None, field_errors=None):
    if skipped is None:
        skipped = []
    if (system["water_source_id"] != source
            or system["water_source_name"] != SYSTEMS[source]
            or set(system) != {"water_source_id", "water_source_name", "resources"}
            or not isinstance(system["resources"], list) or not system["resources"]):
        raise ValueError("Wrong source or no data for selected month")
    rows = []
    seen = set()
    for group in system["resources"]:
        market, category = group["market_type"], group["category_type"]
        if (market not in ("Allocation", "Entitlement") or not isinstance(category, str)
                or not category.strip() or set(group) != {"market_type", "category_type", "resources"}
                or not isinstance(group["resources"], list)):
            raise ValueError("Incomplete market or unexpected category")
        if not group["resources"]:
            if empty is None:
                raise ValueError("Unverified empty market category")
            empty.append(f"{market} ({category})")
            continue
        for pos, item in enumerate(group["resources"], 1):
            # A different month could mean the source ignored the date filter.
            record = item if isinstance(item, dict) else {}
            # Check identifiable keys even when a value in that row is unreadable.
            zone = record.get("trading_zone")
            if record and (zone is None or (isinstance(zone, str) and plain(zone))):
                key = (market, plain(category), plain(zone))
                if key in seen:
                    raise ValueError("Duplicate market record")
                seen.add(key)
            stamp = record.get("date")
            if isinstance(stamp, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", stamp) and stamp != month + "-01":
                raise ValueError("Wrong application month")
            label = record.get("id") or f"row {pos}"
            description = f"{market} ({category}), {zone or 'unspecified zone'}, {label}"
            try:
                if stamp != month + "-01":
                    raise ValueError("Missing or invalid month")
                row = market_row(item, market, category, month)
            except (ValueError, KeyError, TypeError, OverflowError) as exc:
                skipped.append(f"{description}: {exc}")
                continue
            if field_errors is not None and "invalid_fields" in row:
                field_errors.append(description + ": " + ", ".join(row["invalid_fields"]))
            rows.append(row)
    if not rows:
        raise ValueError("No verifiable market records")
    return rows


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("system", help="regulated river name fragment or water source ID")
    parser.add_argument("--month", help="YYYY-MM, default previous calendar month")
    parser.add_argument("--market", type=str.lower, choices=["allocation", "entitlement"])
    parser.add_argument("--zone", help="exact zone code or full published label")
    parser.add_argument("--json", action="store_true")
    meta = provenance(BASE, OWNER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        zone = plain(args.zone)
        if not plain(args.system) or (args.zone is not None and not zone):
            raise Invalid("Supply nonempty filters")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        previous = today.replace(day=1) - timedelta(days=1)
        month = previous.strftime("%Y-%m") if args.month is None else re.sub("[\u2010-\u2015\u2212]", "-", args.month)
        if not re.fullmatch(r"[1-9]\d{3}-(?:0[1-9]|1[0-2])", month) or month > today.strftime("%Y-%m"):
            raise Invalid("Use YYYY-MM up to the current Sydney month")
        source = resolve(args.system.strip())
        url = f"{BASE}/{source}/trades?startDate={month}&endDate={month}"
        system = fetch(url)
        empty, skipped, field_errors = [], [], []
        rows = [] if system is None else parse(system, source, month, empty, skipped, field_errors)
        matches = [r for r in rows if (not args.market or r["market"].lower() == args.market)
                   and (not zone or (r["trading_zone"] and zone in
                        (plain(r["trading_zone"]), plain(r["trading_zone"].split()[0]))))]
        if rows and not matches and not (empty or skipped):
            listed = sorted({r["market"] + " / " + (r["trading_zone"] or "unspecified zone") for r in rows})
            raise Invalid(f"No matching market or zone for {SYSTEMS[source]} in {month}. "
                          "Published combinations: " + " | ".join(listed) + ". Trading activity unknown.")
        meta = provenance(url, OWNER, licence=CREDIT, latest_data=month)
        meta.update(water_source=SYSTEMS[source], water_source_id=source,
                    total=len(rows) + len(skipped), returned=len(matches), paging_complete=True, note=NOTE,
                    partial_month=month == today.strftime("%Y-%m"), historical=month < previous.strftime("%Y-%m"))
        if skipped:
            meta.update(skipped=skipped, skipped_count=len(skipped))
            meta["note"] += f" Skipped {len(skipped)} unreadable records: " + " | ".join(skipped) + "."
        if empty:
            meta["note"] += " Coverage unknown for empty categories including " + ", ".join(empty) + "."
        if field_errors:
            meta["partial"] = True
            meta["note"] += " Unreadable additional figures left unknown: " + " | ".join(field_errors) + "."
        if empty or skipped:
            meta["partial"] = True
            if not matches:
                return error_envelope(6, "No verified match in partial trade data. " + meta["note"], meta)
        if not rows:
            meta["note"] = "No trades listed for this month. Trading activity unknown. " + NOTE
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta, retry_after=exc.retry_after)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify WaterInsights trades: {exc}", meta)


def value(x):
    return "unknown" if x is None else str(x)


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(CREDIT, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["water_source"], m["latest_data"], "(partial)" if m["partial_month"] else "",
              m["returned"], "of", m["total"], "records")
        print(m["note"])
        print("Zone | Market | Category | Commercial trades | Commercial quantity | VWAP")
        for r in data["results"]:
            print(r["trading_zone"] or "unspecified", r["market"], r["category"], value(r["commercial_trades"]),
                  value(r["commercial_quantity"])+" "+r["quantity_unit"],
                  value(r["vwap_aud"])+" "+r["price_unit"], sep=" | ")
            for prefix, label in (("zero_dollar", "Zero-dollar"), ("irrigation", "Irrigation")):
                count, volume = r.get(prefix + "_trades"), r.get(prefix + "_volume")
                if count is not None or volume is not None:
                    unit = "ML" if r["market"] == "Allocation" else "(unit unspecified)"
                    print("  ", label, "trades", value(count), "volume", value(volume), unit)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
